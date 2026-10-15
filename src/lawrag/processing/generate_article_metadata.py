"""Generate resumable generated_title/generated_summary metadata for untitled Articles.

Run `make generate-article-metadata ARGS="--limit 10"` first and inspect the examples. Remove
`--limit` to process the remaining corpus; completed rows are checkpointed for resume.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

from lawrag.config import get_settings
from lawrag.processing.chunker import unique_key
from lawrag.processing.generated_metadata import read_generated_metadata, source_hash
from lawrag.processing.parser import parse_document
from lawrag.storage.raw import RawStore


class ArticleMetadata(BaseModel):
    generated_title: str = Field(min_length=5, max_length=180)
    generated_summary: str = Field(min_length=20, max_length=500)


SYSTEM_PROMPT = """Bạn là công cụ tạo metadata tìm kiếm cho văn bản pháp luật Việt Nam.
Chỉ dùng thông tin có trong nguyên văn Điều. Không thêm căn cứ, điều kiện, đối tượng hay hệ quả
pháp lý không được nêu. Tiêu đề là một cụm ngắn mô tả chủ đề, không giả làm tiêu đề chính thức.
Tóm tắt 1–2 câu, trung tính, giữ đúng phạm vi và thuật ngữ trong nguồn. Đây chỉ là metadata hỗ trợ
tìm kiếm, tuyệt đối không thay thế nguyên văn hoặc được dùng làm trích dẫn."""


def candidates(store: RawStore, chunks_path: Path) -> list[dict[str, str]]:
    """Use processed chunks to identify in-scope Articles, then parse only their raw documents."""
    if not chunks_path.exists():
        raise SystemExit(f"không thấy {chunks_path}; chạy `make process` trước")
    wanted: set[str] = set()
    with chunks_path.open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{chunks_path}:{line_number}: JSON không hợp lệ: {exc}") from exc
            meta = chunk.get("metadata") or {}
            if (
                meta.get("unit") == "article"
                and meta.get("article_number")
                and not meta.get("article_title")
            ):
                article_id = (
                    chunk.get("parent_id") or str(chunk.get("chunk_id", "")).split("~", 1)[0]
                )
                if article_id:
                    wanted.add(article_id)
    doc_ids = {article_id.split(":", 1)[0] for article_id in wanted}
    paths = [path for path in sorted(store.docs.glob("*.json")) if path.stem in doc_ids]
    result: list[dict[str, str]] = []
    for path in paths:
        doc = store.read_json(path) or {}
        doc_id = str(doc.get("id") or path.stem)
        doc = {**doc, "id": doc_id}
        parsed = parse_document(doc)
        used: set[str] = set()
        for article in parsed.articles:
            key = unique_key(article.number, article.order_index, used)
            article_id = f"{doc_id}:{key}"
            if (
                article_id not in wanted
                or article.unit != "article"
                or not article.number
                or article.title.strip()
                or not article.text.strip()
            ):
                continue
            result.append(
                {
                    "article_id": article_id,
                    "doc_id": doc_id,
                    "number": article.number,
                    "text": article.text,
                }
            )
    return result


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument(
        "--out",
        type=Path,
        default=settings.data_dir / "processed" / "generated_article_metadata.jsonl",
    )
    parser.add_argument(
        "--limit", type=int, default=0, help="chỉ xử lý N Điều đầu tiên chưa có cache khớp"
    )
    parser.add_argument("--concurrency", type=int, default=2, help="số yêu cầu LLM đồng thời")
    parser.add_argument("--max-source-chars", type=int, default=24000)
    args = parser.parse_args(argv)
    if args.concurrency < 1 or args.max_source_chars < 1000:
        parser.error("--concurrency phải >= 1 và --max-source-chars phải >= 1000")

    store = RawStore(args.raw_dir)
    found = candidates(store, settings.data_dir / "processed" / "chunks.jsonl")
    cached = read_generated_metadata(args.out)
    pending = [item for item in found if not _cache_matches(cached, item)]
    if args.limit:
        pending = pending[: args.limit]
    print(f"Điều thiếu tiêu đề trong phạm vi: {len(found)}; cần sinh lần này: {len(pending)}")
    if not pending:
        print(f"Không có việc mới; cache: {args.out}")
        return 0

    from langchain_core.messages import HumanMessage, SystemMessage

    from lawrag.agent.llm import chat_model, invoke_structured

    llm = chat_model(settings, thinking=False)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    def generate(item: dict[str, str]) -> dict[str, str]:
        source = item["text"][: args.max_source_chars]
        prompt = (
            f"Hãy tạo metadata cho Điều {item['number']} chỉ dựa trên nguyên văn dưới đây.\n\n"
            f"NGUYÊN VĂN:\n{source}"
        )
        result = invoke_structured(
            llm,
            ArticleMetadata,
            [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=prompt)],
            retries=1,
        )
        return {
            "article_id": item["article_id"],
            "doc_id": item["doc_id"],
            "number": item["number"],
            "source_sha256": source_hash(item["text"]),
            "generated_title": result.generated_title.strip(),
            "generated_summary": result.generated_summary.strip(),
            "model": settings.llm_model,
            "generated_at": datetime.now(UTC).isoformat(),
        }

    succeeded = failed = 0
    with args.out.open("a", encoding="utf-8") as output:
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = {pool.submit(generate, item): item for item in pending}
            for future in as_completed(futures):
                item = futures[future]
                try:
                    row = future.result()
                    output.write(json.dumps(row, ensure_ascii=False) + "\n")
                    output.flush()
                    succeeded += 1
                    print(
                        f"[OK] {row['article_id']} Điều {row['number']}: {row['generated_title']}"
                    )
                except (
                    Exception
                ) as exc:  # keep completed work checkpointed; retry failures next run
                    failed += 1
                    print(
                        f"[FAIL] {item['article_id']}: {type(exc).__name__}: {exc}", file=sys.stderr
                    )
    print(f"Hoàn tất: {succeeded} thành công, {failed} lỗi; cache: {args.out}")
    return 1 if failed else 0


def _cache_matches(cached: dict[str, dict], item: dict[str, str]) -> bool:
    row = cached.get(item["article_id"], {})
    return (
        row.get("source_sha256") == source_hash(item["text"])
        and bool(row.get("generated_title", "").strip())
        and bool(row.get("generated_summary", "").strip())
    )


if __name__ == "__main__":
    sys.exit(main())
