"""Sinh tiêu đề tạm và tóm tắt bằng LLM cho các Điều parser báo không có tiêu đề, ghi vào chunks.jsonl.

Bước duy nhất trong `processing/` gọi LLM, và là bước tùy chọn: chạy sau `make process`, đọc
`chunks.jsonl`, chỉ đụng tới chunk có `article_title` rỗng, ghi vào `generated_title` /
`generated_summary` (trường riêng, đánh dấu do máy sinh). `Chunk.embedding_text` sẽ dùng chúng;
`text` và `citation` thì không, nên trích dẫn không bao giờ chứa chữ do máy bịa.

Cùng một Điều tách thành nhiều chunk Khoản thì chỉ gọi LLM một lần (theo `parent_id`). Chạy lại
là ghi đè; `--only-missing` bỏ qua chunk đã có tiêu đề tạm để tiếp tục sau khi ngắt.

    make titles
    .venv/bin/python -m lawrag.processing.titles [--limit N] [--only-missing]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import titles as prompt
from lawrag.config import get_settings
from lawrag.schemas import Chunk

MAX_TITLE_CHARS = 120
MAX_SUMMARY_CHARS = 400


class TitleDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3)
    summary: str = ""


def article_key(chunk: Chunk) -> str:
    return chunk.parent_id or chunk.chunk_id


def needs_title(chunk: Chunk, *, only_missing: bool) -> bool:
    if chunk.metadata.article_title:
        return False
    if only_missing and chunk.metadata.generated_title:
        return False
    return True


def generate_titles(
    llm: BaseChatModel, chunks: Iterable[Chunk], *, only_missing: bool = False, limit: int = 0
) -> tuple[list[Chunk], dict[str, int]]:
    """Trả danh sách chunk mới (thứ tự giữ nguyên) và số liệu: articles, calls, skipped."""
    chunks = list(chunks)
    stats = {"articles": 0, "calls": 0, "chunks_updated": 0}
    drafts: dict[str, TitleDraft | None] = {}
    # Văn bản của Điều: ghép các chunk Khoản lại để LLM đọc cả Điều
    texts: dict[str, list[str]] = {}
    citations: dict[str, str] = {}
    for c in chunks:
        if needs_title(c, only_missing=only_missing):
            key = article_key(c)
            texts.setdefault(key, []).append(c.text)
            citations.setdefault(key, c.citation)

    for key in list(texts)[: limit or None]:
        stats["articles"] += 1
        try:
            draft = invoke_structured(
                llm, TitleDraft, prompt.build_messages(citations[key], "\n".join(texts[key]))
            )
        except ValueError:
            draft = None
        stats["calls"] += 1
        drafts[key] = draft

    out: list[Chunk] = []
    for c in chunks:
        key = article_key(c)
        draft = drafts.get(key)
        if draft is None:
            out.append(c)
            continue
        meta = c.metadata.model_copy(
            update={
                "generated_title": draft.title.strip()[:MAX_TITLE_CHARS],
                "generated_summary": draft.summary.strip()[:MAX_SUMMARY_CHARS] or None,
            }
        )
        out.append(c.model_copy(update={"metadata": meta}))
        stats["chunks_updated"] += 1
    return out, stats


def read_chunks(path: Path) -> list[Chunk]:
    return [
        Chunk.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_chunks(path: Path, chunks: Iterable[Chunk]) -> int:
    n = 0
    with path.open("w", encoding="utf-8") as fh:
        for c in chunks:
            fh.write(c.model_dump_json() + "\n")
            n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument("--limit", type=int, default=0, help="số Điều tối đa, để thử")
    parser.add_argument("--only-missing", action="store_true", help="bỏ qua Điều đã có tiêu đề tạm")
    args = parser.parse_args(argv)

    if not args.chunks.exists():
        raise SystemExit(f"không thấy {args.chunks}; chạy `make process`")
    from lawrag.agent.llm import make_llm

    chunks = read_chunks(args.chunks)
    updated, stats = generate_titles(
        make_llm(settings), chunks, only_missing=args.only_missing, limit=args.limit
    )
    write_chunks(args.chunks, updated)
    print(
        f"Điều không có tiêu đề: {stats['articles']}, lượt LLM: {stats['calls']}, chunk cập nhật: {stats['chunks_updated']}"
    )
    print(f"đã ghi lại {args.chunks}; chạy `make index` để embedding lại các chunk đó")
    return 0


if __name__ == "__main__":
    sys.exit(main())
