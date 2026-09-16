"""Sinh câu hỏi nháp cho nhóm 1 và 2 của bộ kiểm thử bằng LLM, theo khía cạnh, rồi lọc tự động.

Đây là bản **nháp**: người vẫn duyệt lại toàn bộ và gán nhãn cuối (đề cương 3.5, rủi ro 4.4).
Hai bộ lọc tự động trước khi đưa cho người duyệt:

1. Bỏ câu có tham chiếu nội bộ ("điều này", "khoản trên", "theo quy định tại Điều...") — câu như
   thế không đứng một mình được.
2. Bỏ câu mà đoạn nguồn **không nằm trong top 40** của truy xuất: câu hỏi mà chính hệ thống không
   tìm lại được đoạn gốc thì hoặc câu hỏi tối nghĩa, hoặc đoạn gốc quá giống đoạn khác; loại
   sớm để bộ kiểm thử không chứa câu không ai trả lời được.

Nhóm 2 (multi-hop): với Điều của một luật, tìm đoạn hướng dẫn trong các nghị định / thông tư
liên quan (quan hệ mã 9 chiều vào) rồi yêu cầu LLM viết câu cần cả hai đoạn.

    .venv/bin/python -m lawrag.eval.draft_questions --doc-ids 139264 --limit 30
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, ConfigDict, Field

from lawrag.agent.llm import invoke_structured
from lawrag.agent.prompts import draft_questions as prompt
from lawrag.config import Settings, get_settings
from lawrag.eval.testset import ExpectedRef, Question, write_questions
from lawrag.retrieval.filters import RetrievalFilters
from lawrag.retrieval.retriever import Retriever
from lawrag.schemas import Chunk
from lawrag.storage.raw import RawStore

TOP_K_CHECK = 40
MAX_ASPECTS = 5
GUIDANCE_CODE = 9

INTERNAL_REF_RE = re.compile(
    r"(điều này|khoản này|khoản trên|điểm này|quy định tại|theo điều|tại điều|nêu trên|nói trên"
    r"|văn bản này|nghị định này|luật này)",
    re.IGNORECASE,
)


class DraftItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aspect: str = ""
    question: str
    answer: str = ""
    needs_both: bool = False


class DraftSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[DraftItem] = Field(default_factory=list)


def has_internal_reference(question: str) -> bool:
    return bool(INTERNAL_REF_RE.search(question or ""))


def source_in_top_k(
    retriever: Retriever, question: str, chunk_ids: set[str], k: int = TOP_K_CHECK
) -> bool:
    hits = retriever.candidates(question, filters=RetrievalFilters(validity="all"), top_k=k)
    return any(h.chunk.chunk_id in chunk_ids for h in hits)


def article_chunks(chunks: Iterable[Chunk]) -> list[Chunk]:
    """Chỉ chunk cấp Điều, còn hiệu lực, có tiêu đề (Điều không tiêu đề thường là chuyển tiếp)."""
    return [
        c
        for c in chunks
        if c.level == "article"
        and (c.metadata.article_eff_effect or c.metadata.eff_effect)
        in ("in_force", "expired_partial")
        and c.metadata.article_number
    ]


def guidance_doc_ids(relations: Iterable[dict], doc_id: str) -> list[str]:
    return [
        str(r["source_doc_id"])
        for r in relations
        if str(r.get("target_doc_id")) == doc_id
        and int(r.get("reference_type", 0)) == GUIDANCE_CODE
    ]


def find_guidance(retriever: Retriever, chunk: Chunk, doc_ids: list[str]) -> Chunk | None:
    if not doc_ids:
        return None
    query = chunk.metadata.article_title or chunk.text[:200]
    hits = retriever.candidates(
        query, filters=RetrievalFilters(validity="all", doc_ids=doc_ids), top_k=3
    )
    return hits[0].chunk if hits else None


def draft_for_chunk(
    llm: BaseChatModel,
    retriever: Retriever,
    chunk: Chunk,
    *,
    guidance: Chunk | None = None,
    snapshot_date: str | None = None,
    stats: dict[str, int] | None = None,
    top_k_check: int = TOP_K_CHECK,
) -> list[Question]:
    """Câu hỏi nháp cho một Điều: nhóm 1, hoặc nhóm 2 nếu có đoạn hướng dẫn."""
    stats = stats if stats is not None else {}
    result = invoke_structured(
        llm,
        DraftSet,
        prompt.build_messages(
            chunk.citation,
            chunk.text,
            guidance_citation=guidance.citation if guidance else None,
            guidance_text=guidance.text if guidance else None,
        ),
    )
    out: list[Question] = []
    for i, item in enumerate(result.items[:MAX_ASPECTS], start=1):
        q = item.question.strip()
        if not q:
            continue
        if has_internal_reference(q):
            stats["dropped_internal_ref"] = stats.get("dropped_internal_ref", 0) + 1
            continue
        multi = bool(guidance and item.needs_both)
        sources = {chunk.chunk_id} | ({guidance.chunk_id} if guidance else set())
        if not source_in_top_k(retriever, q, sources, k=top_k_check):
            stats["dropped_not_in_top_k"] = stats.get("dropped_not_in_top_k", 0) + 1
            continue
        refs = [ExpectedRef(doc_id=chunk.doc_id, article_number=str(chunk.metadata.article_number))]
        if multi and guidance and guidance.metadata.article_number:
            refs.append(
                ExpectedRef(
                    doc_id=guidance.doc_id,
                    article_number=str(guidance.metadata.article_number),
                    clause_number=guidance.metadata.clause_number,
                )
            )
        out.append(
            Question(
                id=f"draft-{chunk.chunk_id.replace(':', '-')}-{i}",
                group=2 if multi else 1,
                question=q,
                expected_refs=refs,
                expected_answer=item.answer.strip() or None,
                snapshot_date=snapshot_date,
                annotator="llm-draft",
                note=f"bản nháp theo khía cạnh: {item.aspect}".strip(),
            )
        )
    stats["kept"] = stats.get("kept", 0) + len(out)
    return out


def draft_questions(
    llm: BaseChatModel,
    retriever: Retriever,
    chunks: list[Chunk],
    *,
    relations: list[dict] | None = None,
    snapshot_date: str | None = None,
    limit: int = 0,
    top_k_check: int = TOP_K_CHECK,
) -> tuple[list[Question], dict[str, int]]:
    stats: dict[str, int] = {}
    questions: list[Question] = []
    by_doc: dict[str, list[str]] = {}
    for chunk in article_chunks(chunks)[: limit or None]:
        if chunk.doc_id not in by_doc:
            by_doc[chunk.doc_id] = guidance_doc_ids(relations or [], chunk.doc_id)
        guidance = find_guidance(retriever, chunk, by_doc[chunk.doc_id])
        questions.extend(
            draft_for_chunk(
                llm,
                retriever,
                chunk,
                guidance=guidance,
                snapshot_date=snapshot_date,
                stats=stats,
                top_k_check=top_k_check,
            )
        )
    return questions, stats


def main(argv: list[str] | None = None) -> int:
    settings: Settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument(
        "--relations", type=Path, default=settings.data_dir / "processed" / "relations.jsonl"
    )
    parser.add_argument("--doc-ids", nargs="*", help="chỉ lấy Điều của các văn bản này")
    parser.add_argument("--limit", type=int, default=0, help="số Điều tối đa")
    parser.add_argument(
        "--out", type=Path, default=settings.data_dir / "testset" / "questions.draft.jsonl"
    )
    args = parser.parse_args(argv)

    if not args.chunks.exists():
        raise SystemExit(f"không thấy {args.chunks}; chạy `make process`")
    from lawrag.agent.llm import make_llm

    chunks = [
        Chunk.model_validate_json(line)
        for line in args.chunks.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.doc_ids:
        wanted = {str(d) for d in args.doc_ids}
        chunks = [c for c in chunks if c.doc_id in wanted]
    relations = list(RawStore.read_jsonl(args.relations))
    retriever = Retriever.from_settings(settings)
    questions, stats = draft_questions(
        make_llm(settings),
        retriever,
        chunks,
        relations=relations,
        snapshot_date=settings.snapshot_date,
        limit=args.limit,
    )
    n = write_questions(args.out, questions)
    print(f"câu hỏi nháp: {n} -> {args.out}")
    print(f"bỏ vì tham chiếu nội bộ: {stats.get('dropped_internal_ref', 0)}")
    print(
        f"bỏ vì đoạn nguồn không nằm trong top {TOP_K_CHECK}: {stats.get('dropped_not_in_top_k', 0)}"
    )
    print("người duyệt lại toàn bộ rồi mới ghép vào questions.jsonl")
    return 0


if __name__ == "__main__":
    sys.exit(main())
