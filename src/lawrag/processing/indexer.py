"""Đánh chỉ mục: data/processed/chunks.jsonl -> Qdrant, vector dense và sparse của BGE-M3.

Module này chỉ điều phối. Hai thứ nó không tự định nghĩa, vì đã có nơi khác giữ:

    hình dạng collection   storage/qdrant.py     tên vector, payload, id point, payload index
    mô hình embedding      retrieval/embedder.py protocol `Embedder`, bản thật bọc FlagEmbedding

Giữ như vậy để bên ghi (module này) và bên đọc (`retrieval/`) không bao giờ lệch nhau: đổi hình
dạng collection thì sửa một chỗ, cả hai bên cùng theo.

Chạy lại là upsert chứ không sinh bản trùng, vì `point_id` sinh tất định từ `chunk_id`. Đổi cách
chunk thì chạy `make process` rồi chạy lại lệnh này, không phải crawl lại.

    make reindex
    .venv/bin/python -m lawrag.processing.indexer [--batch-size 32] [--limit N] [--recreate]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Iterator
from itertools import batched
from pathlib import Path

from qdrant_client import QdrantClient

from lawrag.config import get_settings

# `processing` phụ thuộc `retrieval/embedder.py` đúng như docstring của file đó nói: một protocol
# để cả hai bên dùng chung một cách gọi BGE-M3. Chiều ngược lại (retrieval import processing) mới
# là chiều bị cấm.
from lawrag.retrieval.embedder import Embedder
from lawrag.schemas import Chunk
from lawrag.storage.qdrant import ensure_collection, make_client, make_point

DEFAULT_BATCH_SIZE = 32
PROGRESS_EVERY = 500


def iter_chunks(path: Path, limit: int = 0) -> Iterator[Chunk]:
    """Đọc chunks.jsonl theo dòng. `limit` đếm chunk thật sự đọc được, không đếm dòng trống."""
    read = 0
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            yield Chunk.model_validate_json(line)
            read += 1
            if limit and read >= limit:
                return


def index_chunks(
    client: QdrantClient,
    collection: str,
    embedder: Embedder,
    chunks: Iterable[Chunk],
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    recreate: bool = False,
    progress_every: int = PROGRESS_EVERY,
) -> int:
    """Embedding theo lô rồi upsert. Trả về số chunk đã nạp.

    Nhận client và embedder từ ngoài để test chạy được trên Qdrant in-memory với mô hình giả,
    không cần Docker và không tải trọng số.
    """
    created = ensure_collection(client, collection, recreate=recreate)
    print(f"collection {collection!r}: {'vừa tạo' if created else 'đã có, nạp thêm là upsert'}")

    done = 0
    next_report = progress_every
    for batch in batched(chunks, batch_size):
        embeddings = embedder.embed_documents([c.embedding_text for c in batch])
        points = [
            make_point(chunk, emb.dense, emb.sparse_indices, emb.sparse_values)
            for chunk, emb in zip(batch, embeddings, strict=True)
        ]
        client.upsert(collection_name=collection, points=points, wait=True)
        done += len(batch)
        if done >= next_report:
            print(f"  đã nạp {done} chunk")
            next_report += progress_every
    return done


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--chunks",
        type=Path,
        default=settings.data_dir / "processed" / "chunks.jsonl",
        help="file chunk sinh ra bởi `make process`",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="số chunk mỗi lượt embedding; giảm xuống nếu máy thiếu RAM",
    )
    parser.add_argument("--limit", type=int, default=0, help="chỉ nạp N chunk đầu, để chạy thử")
    parser.add_argument(
        "--recreate", action="store_true", help="xóa collection cũ rồi tạo lại từ đầu"
    )
    args = parser.parse_args(argv)

    if not args.chunks.exists():
        raise SystemExit(f"không thấy {args.chunks}; chạy `make process` trước")
    if settings.qdrant_url == ":memory:":
        print("chú ý: QDRANT_URL=':memory:', chỉ mục mất khi tiến trình kết thúc")

    # Import nặng (kéo theo torch), chỉ nạp khi thật sự chạy chứ không lúc import module.
    from lawrag.retrieval.embedder import BGEM3Embedder

    print(f"nạp {settings.embedding_model} trên {settings.embedding_device}…")
    embedder = BGEM3Embedder(settings.embedding_model, settings.embedding_device, args.batch_size)

    client = make_client(settings.qdrant_url)
    total = index_chunks(
        client,
        settings.qdrant_collection,
        embedder,
        iter_chunks(args.chunks, args.limit),
        batch_size=args.batch_size,
        recreate=args.recreate,
    )

    info = client.get_collection(settings.qdrant_collection)
    print(f"chunk đã nạp: {total} <- {args.chunks}")
    print(f"point trong collection {settings.qdrant_collection!r}: {info.points_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
