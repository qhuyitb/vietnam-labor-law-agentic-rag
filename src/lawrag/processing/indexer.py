"""Đánh chỉ mục: data/processed/chunks.jsonl -> Qdrant, vector dense và sparse của BGE-M3.

Module này chỉ điều phối. Hai thứ nó không tự định nghĩa, vì đã có nơi khác giữ:

    hình dạng collection   storage/qdrant.py     tên vector, payload, id point, payload index
    mô hình embedding      retrieval/embedder.py protocol `Embedder`, bản thật bọc FlagEmbedding

Giữ như vậy để bên ghi (module này) và bên đọc (`retrieval/`) không bao giờ lệch nhau: đổi hình
dạng collection thì sửa một chỗ, cả hai bên cùng theo.

Chạy lại là upsert chứ không sinh bản trùng, vì `point_id` sinh tất định từ `chunk_id`. Đổi cách
chunk thì chạy `make process` rồi chạy lại lệnh này, không phải crawl lại.

Hai điều để chạy nhanh và dừng được giữa chừng:
- Chunk được sắp theo độ dài trước khi chia lô. Mô hình đệm (padding) mọi chuỗi trong lô tới chuỗi
  dài nhất, nên một chunk dài lọt vào lô chunk ngắn làm cả lô chậm theo. Vector không đổi, chỉ
  thứ tự nạp đổi; số "đã nạp" in ra vì thế tăng nhanh lúc đầu và chậm dần về cuối.
- `--resume` bỏ qua chunk đã có trong collection (tra theo `point_id`), để chạy lại sau khi dừng
  không phải embedding lại từ đầu. Không dùng chung với `--recreate`.

`--payload-only` chỉ ghi lại payload, không embedding: dùng khi `make process` đổi metadata (hiệu
lực, cờ) mà không đổi chữ đem đi embedding. Trước khi ghi, mọi chunk phải có sẵn point và
`embedding_text` dựng lại từ payload cũ phải trùng từng ký tự; lệch một chunk thì dừng, không ghi
gì, vì vector cũ khi đó không còn khớp chữ, phải chạy `make index` (GPU) thay vì lệnh này.

`--sync` là bước cuối của DAG Airflow (deviation #92): so chunks.jsonl với collection, chỉ embedding
chunk mới hoặc đổi chữ (CPU, ~30 chunk/phút), xóa point không còn trong chunks.jsonl, rồi ghi lại
payload như `--payload-only`. Quá `--max-embed` chunk (mặc định 2.000, khoảng 1 giờ CPU, thường do
đổi parser/chunker) thì dừng trước khi ghi gì, phải embedding lại trên GPU thuê bằng `make index`.

    make index
    make index-payload
    make index-sync
    .venv/bin/python -m lawrag.processing.indexer [--batch-size 32] [--limit N]
        [--recreate | --resume | --payload-only | --sync [--max-embed 2000]]
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from itertools import batched
from pathlib import Path

from qdrant_client import QdrantClient, models
from qdrant_client.http.exceptions import ResponseHandlingException

from lawrag.config import get_settings

# `processing` phụ thuộc `retrieval/embedder.py` đúng như docstring của file đó nói: một protocol
# để cả hai bên dùng chung một cách gọi BGE-M3. Chiều ngược lại (retrieval import processing) mới
# là chiều bị cấm.
from lawrag.retrieval.embedder import Embedder
from lawrag.schemas import Chunk
from lawrag.storage.qdrant import (
    chunk_to_payload,
    ensure_collection,
    ensure_payload_indexes,
    make_client,
    make_point,
    payload_to_chunk,
    point_id,
)

DEFAULT_BATCH_SIZE = 32
PAYLOAD_BATCH_SIZE = 256
PROGRESS_EVERY = 500
# Lỗi mạng (timeout, đứt kết nối) khi gọi Qdrant thì thử lại vài lần, chờ tăng dần. Upsert an toàn để
# lặp vì point_id tất định theo chunk_id. Lỗi HTTP do server trả (UnexpectedResponse) không thử lại.
RETRIES = 3
RETRY_WAIT_S = 5.0
# Ngưỡng của `--sync`: trên CPU ~30 chunk/phút (deviation #13), 2.000 chunk khoảng 1 giờ.
SYNC_MAX_EMBED = 2000


def with_retry[T](
    call: Callable[[], T],
    *,
    retries: int = RETRIES,
    wait_s: float = RETRY_WAIT_S,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Gọi `call`, gặp lỗi mạng của qdrant-client thì thử lại tối đa `retries` lần, chờ 1×, 2×, 3×."""
    for attempt in range(retries + 1):
        try:
            return call()
        except ResponseHandlingException as exc:
            if attempt == retries:
                raise
            delay = wait_s * (attempt + 1)
            print(f"  lỗi mạng khi gọi Qdrant ({exc}); thử lại sau {delay:.0f} s", file=sys.stderr)
            sleep(delay)
    raise AssertionError("không tới được đây")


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
    resume: bool = False,
    sort_by_length: bool = True,
    progress_every: int = PROGRESS_EVERY,
    retries: int = RETRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Embedding theo lô rồi upsert. Trả về số chunk đã nạp trong lượt này.

    Nhận client và embedder từ ngoài để test chạy được trên Qdrant in-memory với mô hình giả,
    không cần Docker và không tải trọng số.
    """
    if resume and recreate:
        raise ValueError("--resume và --recreate loại trừ nhau")
    created = ensure_collection(client, collection, recreate=recreate)
    print(f"collection {collection!r}: {'vừa tạo' if created else 'đã có, nạp thêm là upsert'}")

    ordered = sorted(chunks, key=lambda c: len(c.embedding_text)) if sort_by_length else chunks
    done = skipped = 0
    next_report = progress_every
    for batch in batched(ordered, batch_size):
        if resume and not created:
            ids = [point_id(c.chunk_id) for c in batch]
            found = with_retry(
                lambda ids=ids: client.retrieve(
                    collection, ids=ids, with_payload=False, with_vectors=False
                ),
                retries=retries,
                sleep=sleep,
            )
            existing = {str(point.id) for point in found}
            batch = tuple(c for c, pid in zip(batch, ids, strict=True) if pid not in existing)
            skipped += len(ids) - len(batch)
            if not batch:
                continue
        embeddings = embedder.embed_documents([c.embedding_text for c in batch])
        points = [
            make_point(chunk, emb.dense, emb.sparse_indices, emb.sparse_values)
            for chunk, emb in zip(batch, embeddings, strict=True)
        ]
        with_retry(
            lambda points=points: client.upsert(
                collection_name=collection, points=points, wait=True
            ),
            retries=retries,
            sleep=sleep,
        )
        done += len(batch)
        if done >= next_report:
            print(f"  đã nạp {done} chunk")
            next_report += progress_every
    if skipped:
        print(f"bỏ qua {skipped} chunk đã có trong collection (--resume)")
    return done


class SyncTooLargeError(RuntimeError):
    """Phần phải embedding vượt ngưỡng `--max-embed`: để GPU làm, không chạy hàng giờ trên CPU."""


@dataclass
class SyncResult:
    embedded: int
    deleted: int
    payloads: int


def sync_index(
    client: QdrantClient,
    collection: str,
    chunks: Iterable[Chunk],
    load_embedder: Callable[[], Embedder],
    *,
    max_embed: int = SYNC_MAX_EMBED,
    batch_size: int = DEFAULT_BATCH_SIZE,
) -> SyncResult:
    """Đưa collection về khớp chunks.jsonl, chỉ embedding phần chênh lệch.

    Kiểm ngưỡng trước khi ghi bất cứ gì. Chỉ nạp mô hình (`load_embedder`) khi có chunk phải
    embedding, nên lượt chỉ đổi metadata vẫn nhanh như `--payload-only`. Dừng giữa chừng thì chạy
    lại: lần sau chỉ còn phần chưa xong.
    """
    chunks = list(chunks)
    diff = diff_index(client, collection, chunks)
    to_embed = diff.missing + diff.changed
    print(
        f"chênh lệch: {len(diff.missing)} chunk mới, {len(diff.changed)} chunk đổi chữ, "
        f"{len(diff.extra)} point thừa"
    )
    if len(to_embed) > max_embed:
        raise SyncTooLargeError(
            f"cần embedding {len(to_embed)} chunk, quá ngưỡng {max_embed} (~30 chunk/phút trên "
            "CPU); chưa ghi gì. Embedding lại trên GPU thuê bằng `make index` (runbook GPU), "
            "rồi chạy lại bước này."
        )
    embedded = 0
    if to_embed:
        embedded = index_chunks(
            client, collection, load_embedder(), to_embed, batch_size=batch_size
        )
    if diff.extra:
        with_retry(
            lambda: client.delete(
                collection, points_selector=models.PointIdsList(points=diff.extra), wait=True
            )
        )
    payloads = refresh_payloads(client, collection, chunks)
    return SyncResult(embedded, len(diff.extra), payloads)


class PayloadMismatchError(RuntimeError):
    """Collection không khớp chunks.jsonl về chữ đem đi embedding; chỉ ghi payload là sai."""


@dataclass
class IndexDiff:
    """Chênh lệch giữa chunks.jsonl và collection."""

    missing: list[Chunk]  # chưa có point
    changed: list[Chunk]  # có point nhưng `embedding_text` khác bản đã nạp, vector cũ sai
    extra: list[str]  # point_id có trong collection mà không còn chunk nào


def diff_index(
    client: QdrantClient,
    collection: str,
    chunks: list[Chunk],
    *,
    batch_size: int = PAYLOAD_BATCH_SIZE,
) -> IndexDiff:
    """So từng chunk với point cùng `point_id`, rồi tìm point thừa bằng cách duyệt hết id."""
    missing: list[Chunk] = []
    changed: list[Chunk] = []
    for batch in batched(chunks, batch_size):
        ids = [point_id(c.chunk_id) for c in batch]
        found = with_retry(
            lambda ids=ids: client.retrieve(
                collection, ids=ids, with_payload=True, with_vectors=False
            )
        )
        stored = {str(point.id): point.payload for point in found}
        for chunk, pid in zip(batch, ids, strict=True):
            if pid not in stored:
                missing.append(chunk)
            elif payload_to_chunk(stored[pid]).embedding_text != chunk.embedding_text:
                changed.append(chunk)

    wanted = {point_id(c.chunk_id) for c in chunks}
    extra: list[str] = []
    offset = None
    while True:
        points, offset = with_retry(
            lambda offset=offset: client.scroll(
                collection, limit=batch_size, offset=offset, with_payload=False
            )
        )
        extra += [str(p.id) for p in points if str(p.id) not in wanted]
        if offset is None:
            break
    return IndexDiff(missing, changed, extra)


def refresh_payloads(
    client: QdrantClient,
    collection: str,
    chunks: Iterable[Chunk],
    *,
    batch_size: int = PAYLOAD_BATCH_SIZE,
) -> int:
    """Ghi đè payload của các point đã có, giữ nguyên vector. Trả về số point đã ghi.

    Kiểm toàn bộ trước rồi mới ghi, để không bao giờ để collection ở trạng thái nửa cũ nửa mới:
    thiếu point, thừa point, hay `embedding_text` khác bản đã nạp đều ném `PayloadMismatchError`.
    """
    chunks = list(chunks)
    diff = diff_index(client, collection, chunks, batch_size=batch_size)
    if diff.missing or diff.changed or diff.extra:
        example = [c.chunk_id for c in diff.missing + diff.changed][:5]
        raise PayloadMismatchError(
            f"thiếu {len(diff.missing)} point, {len(diff.changed)} chunk đổi chữ embedding, "
            f"thừa {len(diff.extra)} point so với chunks.jsonl; ví dụ: {example}. "
            "Chạy `make index-sync` (embedding phần chênh lệch) thay vì chỉ ghi payload."
        )

    for batch in batched(chunks, batch_size):
        client.batch_update_points(
            collection_name=collection,
            update_operations=[
                models.OverwritePayloadOperation(
                    overwrite_payload=models.SetPayload(
                        payload=chunk_to_payload(c), points=[point_id(c.chunk_id)]
                    )
                )
                for c in batch
            ],
            wait=True,
        )
    return len(chunks)


def delete_stale_points(
    client: QdrantClient, collection: str, doc_id: str, keep_chunk_ids: set[str]
) -> int:
    """Xóa point của `doc_id` mà chunk_id không còn trong `keep_chunk_ids`; trả số point đã xóa.

    Dùng khi nhúng lại một văn bản (`--doc-id`): đổi chữ có thể làm một Điều bị tách xuống Khoản
    (vá công thức làm Điều 57 NĐ 145/2020 dài quá ngưỡng), point của chunk_id cũ phải bỏ đi, không thì
    tìm kiếm trả cả đoạn cũ lẫn đoạn mới.
    """
    flt = models.Filter(
        must=[models.FieldCondition(key="doc_id", match=models.MatchValue(value=doc_id))]
    )
    stale: list[str] = []
    offset = None
    while True:
        points, offset = client.scroll(
            collection, scroll_filter=flt, limit=256, offset=offset, with_payload=["chunk_id"]
        )
        stale += [
            str(p.id) for p in points if (p.payload or {}).get("chunk_id") not in keep_chunk_ids
        ]
        if offset is None:
            break
    if stale:
        client.delete(collection, points_selector=models.PointIdsList(points=stale))
    return len(stale)


def load_embedder(batch_size: int) -> Embedder:
    """BGE-M3 thật theo config. Import nặng (kéo theo torch) nên chỉ gọi khi thật sự embedding."""
    from lawrag.retrieval.embedder import BGEM3Embedder

    settings = get_settings()
    print(
        f"nạp {settings.embedding_model} trên {settings.embedding_device}, "
        f"tối đa {settings.embedding_max_length} token…"
    )
    return BGEM3Embedder(
        settings.embedding_model,
        settings.embedding_device,
        batch_size,
        max_length=settings.embedding_max_length,
    )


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
        "--chunk-id",
        help="chỉ embedding và upsert một chunk_id cụ thể (ví dụ: 37876:5)",
    )
    parser.add_argument(
        "--doc-id",
        help="embedding lại mọi chunk của một văn bản và xóa point cũ của nó không còn trong "
        "chunks.jsonl (ví dụ: 152668, sau khi vá công thức)",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--recreate", action="store_true", help="xóa collection cũ rồi tạo lại từ đầu"
    )
    mode.add_argument(
        "--resume", action="store_true", help="bỏ qua chunk đã có trong collection, nạp tiếp"
    )
    mode.add_argument(
        "--payload-only",
        action="store_true",
        help="chỉ ghi lại payload (metadata), giữ vector; dừng nếu chữ embedding đã đổi",
    )
    mode.add_argument(
        "--sync",
        action="store_true",
        help="chỉ embedding chunk mới hoặc đổi chữ, xóa point thừa, ghi lại payload; "
        "dừng nếu phải embedding quá --max-embed chunk",
    )
    parser.add_argument(
        "--max-embed",
        type=int,
        default=SYNC_MAX_EMBED,
        help=f"ngưỡng của --sync (mặc định {SYNC_MAX_EMBED}, khoảng 1 giờ CPU)",
    )
    args = parser.parse_args(argv)

    if not args.chunks.exists():
        raise SystemExit(f"không thấy {args.chunks}; chạy `make process` trước")
    if args.chunk_id and args.doc_id:
        raise SystemExit("chọn một trong --chunk-id hoặc --doc-id")
    if (args.chunk_id or args.doc_id) and (
        args.limit or args.resume or args.recreate or args.payload_only or args.sync
    ):
        raise SystemExit(
            "--chunk-id/--doc-id dùng riêng, không kết hợp với "
            "--limit/--resume/--recreate/--payload-only/--sync"
        )
    if settings.qdrant_url == ":memory:":
        print("chú ý: QDRANT_URL=':memory:', chỉ mục mất khi tiến trình kết thúc")

    if args.payload_only:
        if args.limit:
            raise SystemExit("--payload-only cần cả kho để so số point, không dùng với --limit")
        client = make_client(settings.qdrant_url, settings.qdrant_timeout_s)
        try:
            total = refresh_payloads(client, settings.qdrant_collection, iter_chunks(args.chunks))
        except PayloadMismatchError as exc:
            raise SystemExit(str(exc)) from exc
        print(f"đã ghi lại payload cho {total} point, vector giữ nguyên <- {args.chunks}")
        added = ensure_payload_indexes(client, settings.qdrant_collection)
        if added:
            print(f"tạo thêm payload index còn thiếu: {', '.join(added)}")
        return 0

    if args.sync:
        if args.limit:
            raise SystemExit("--sync cần cả kho để tìm point thừa, không dùng với --limit")
        client = make_client(settings.qdrant_url, settings.qdrant_timeout_s)
        try:
            result = sync_index(
                client,
                settings.qdrant_collection,
                iter_chunks(args.chunks),
                lambda: load_embedder(args.batch_size),
                max_embed=args.max_embed,
                batch_size=args.batch_size,
            )
        except SyncTooLargeError as exc:
            raise SystemExit(str(exc)) from exc
        print(
            f"đã embedding {result.embedded} chunk, xóa {result.deleted} point thừa, "
            f"ghi lại payload cho {result.payloads} point <- {args.chunks}"
        )
        added = ensure_payload_indexes(client, settings.qdrant_collection)
        if added:
            print(f"tạo thêm payload index còn thiếu: {', '.join(added)}")
        return 0

    embedder = load_embedder(args.batch_size)
    client = make_client(settings.qdrant_url, settings.qdrant_timeout_s)
    chunks = iter_chunks(args.chunks, args.limit)
    if args.chunk_id:
        chunks = [chunk for chunk in chunks if chunk.chunk_id == args.chunk_id]
        if not chunks:
            raise SystemExit(f"không tìm thấy chunk_id {args.chunk_id!r} trong {args.chunks}")
        print(f"chỉ nạp chunk {args.chunk_id}")
    if args.doc_id:
        chunks = [chunk for chunk in chunks if chunk.doc_id == args.doc_id]
        if not chunks:
            raise SystemExit(f"không có chunk nào của văn bản {args.doc_id!r} trong {args.chunks}")
        print(f"nạp lại {len(chunks)} chunk của văn bản {args.doc_id}")

    total = index_chunks(
        client,
        settings.qdrant_collection,
        embedder,
        chunks,
        batch_size=args.batch_size,
        recreate=args.recreate,
        resume=args.resume,
    )

    if args.doc_id:
        removed = delete_stale_points(
            client, settings.qdrant_collection, args.doc_id, {c.chunk_id for c in chunks}
        )
        print(f"xóa {removed} point cũ của văn bản {args.doc_id} không còn trong chunks.jsonl")
    info = client.get_collection(settings.qdrant_collection)
    print(f"chunk đã nạp: {total} <- {args.chunks}")
    print(f"point trong collection {settings.qdrant_collection!r}: {info.points_count}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
