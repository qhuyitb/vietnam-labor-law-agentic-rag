"""Đầu vào của judge: mỗi dòng run đã trả lời thành một `JudgeItem` (câu hỏi, câu trả lời, đáp án
mẫu, các đoạn ngữ cảnh nguyên văn).

Judge phải thấy đúng thứ mà generator đã thấy. File run chỉ ghi 1.500 ký tự đầu của mỗi đoạn, nên
nguyên văn lấy lại từ `chunks.jsonl` theo `passage_id`:

- id khớp một chunk thì dùng chunk đó;
- id Điều (`doc:8`) mà kho tách Điều thành các Khoản (`doc:8:1`, `doc:8:2`) thì nối các Khoản theo thứ tự;
- id Khoản (`doc:97:2`) mà Điều là một chunk duy nhất thì dùng chunk của Điều;
- không có gì khớp, hoặc text ghi trong log không phải tiền tố của text chunk (kho khác chỉ mục lúc
  chạy) thì dùng text trong log, và đếm vào `log_mismatch` khi là trường hợp sau.

Mỗi đoạn bắt đầu bằng một dòng đầu (trích dẫn, loại văn bản, ngày ban hành, hiệu lực) giống dòng
`generate.format_passage` cho generator, không có tiền tố markdown: đoạn sẽ là giá trị trong dict
`passages` của state Jev, khóa là `passage_keys` (song song với `passages`).

Chỉ dòng `outcome == "answered"` ngoài nhóm 4 được chấm; dòng khác vào danh sách bỏ qua kèm lý do.

Cách dùng (Task 4 gọi từ CLI):
    build_items(run_path, questions_path, chunks_path, split="dev", context_chars=40000)
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from lawrag.eval.testset import Question, read_questions
from lawrag.schemas import Chunk

ContextSource = Literal["chunks", "log", "mixed", "none"]
SkipReason = Literal["not_answered", "group_4", "error", "no_question", "no_reference"]


class JudgeItem(BaseModel):
    """Một câu đã trả lời, sẵn sàng đưa cho judge."""

    id: str
    group: int
    split: str
    question: str
    answer: str
    reference_answer: str
    passages: list[str]
    passage_ids: list[str]
    passage_keys: list[str]
    context_source: ContextSource
    context_truncated: bool
    log_mismatch: int
    # Số đoạn cuối generate đã bỏ vì vượt ngân sách token. Chỉ để báo cáo: generate ghi
    # `context = kept` vào state nên `context` của dòng run đã không còn các đoạn đó.
    dropped_by_generator: int = 0


class SkippedRow(BaseModel):
    id: str
    reason: SkipReason


class ChunkLookup:
    """Chunk của các văn bản có trong run, đọc từ `chunks.jsonl`."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self._by_id = {c.chunk_id: c for c in chunks}
        self._clauses: dict[tuple[str, str], list[Chunk]] = defaultdict(list)
        for c in chunks:
            if c.level == "clause" and c.metadata.article_number:
                self._clauses[(c.doc_id, c.metadata.article_number)].append(c)
        for group in self._clauses.values():
            group.sort(key=lambda c: (c.position, _clause_order(c)))

    @classmethod
    def load(cls, path: Path, doc_ids: set[str]) -> ChunkLookup:
        """Chỉ dựng `Chunk` cho văn bản có trong run; file chunks lớn nên lọc trước khi validate."""
        chunks: list[Chunk] = []
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip() and json.loads(line).get("doc_id") in doc_ids:
                    chunks.append(Chunk.model_validate_json(line))
        return cls(chunks)

    def get(self, chunk_id: str) -> Chunk | None:
        return self._by_id.get(chunk_id)

    def clauses_of(self, doc_id: str, article: str) -> list[Chunk]:
        """Các chunk Khoản của một Điều, theo thứ tự Khoản."""
        return list(self._clauses.get((doc_id, article), []))


def _clause_order(chunk: Chunk) -> int:
    match = re.match(r"\d+", chunk.metadata.clause_number or "")
    return int(match.group()) if match else 0


def resolve_passage(passage_id: str, chunks: ChunkLookup) -> tuple[str, Chunk] | None:
    """Nguyên văn đầy đủ của một passage id và chunk dùng làm metadata; None nếu kho không có."""
    direct = chunks.get(passage_id)
    if direct is not None:
        return direct.text, direct
    parts = passage_id.split(":")
    if len(parts) == 2:
        clauses = chunks.clauses_of(parts[0], parts[1])
        if clauses:
            return "\n".join(c.text for c in clauses), clauses[0]
    elif len(parts) == 3:
        article = chunks.get(f"{parts[0]}:{parts[1]}")
        if article is not None:
            return article.text, article
    return None


# ---- dòng đầu và khóa đoạn ------------------------------------------------------------------


def _header(citation: str, meta_chunk: Chunk | None) -> str:
    parts = [citation]
    if meta_chunk is not None:
        meta = meta_chunk.metadata
        if meta.doc_type:
            parts.append(meta.doc_type)
        if meta.issue_date:
            parts.append(f"ban hành {meta.issue_date.isoformat()}")
        if meta.eff_from:
            end = meta.eff_to or meta.eff_to_inferred
            parts.append(
                f"hiệu lực {meta.eff_from.isoformat()} → {end.isoformat() if end else 'nay'}"
            )
    return " | ".join(p for p in parts if p)


def _slug(value: str) -> str:
    text = unicodedata.normalize("NFKD", value.casefold().replace("đ", "d"))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _passage_key(passage_id: str, doc_num: str | None) -> str:
    doc_id, *rest = passage_id.split(":")
    key = f"p_{_slug(doc_num or '') or 'doc' + _slug(doc_id)}"
    if rest:
        key += f"_d{_slug(rest[0])}"
    if len(rest) > 1:
        key += f"_k{_slug(rest[1])}"
    return key


# ---- dựng item ------------------------------------------------------------------------------


def _read_raw_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def run_config(run_path: Path) -> dict[str, Any]:
    """Cấu hình ghi trong dòng run đầu tiên có `config`; rỗng nếu không có."""
    for row in _read_raw_rows(run_path):
        config = row.get("config")
        if isinstance(config, dict):
            return config
        if config:
            return {"config": config}
    return {}


def _match_logged(chunk_text: str, logged: str) -> str | None:
    """Nguyên văn đầy đủ nếu text trong log khớp chunk, None nếu không khớp.

    Generator thấy cả Điều kèm dòng tên (`Điều 57. Tên`), còn chunk Khoản đầu hoặc chunk Điều có thể
    không có dòng đó. Log là tiền tố của chunk thì dùng chunk; log là dòng tên cộng tiền tố của chunk
    thì dùng dòng tên cộng chunk, để judge thấy đúng thứ generator đã thấy.
    """
    if not logged or chunk_text.startswith(logged):
        return chunk_text
    heading, _, rest = logged.partition("\n")
    if rest and chunk_text.startswith(rest):
        return f"{heading}\n{chunk_text}"
    # Khoản của Điều không tách chunk: log (cắt ở 1.500 ký tự) nằm giữa chunk Điều. Generator thấy
    # cả Khoản, nên lấy từ chỗ log bắt đầu tới đầu Khoản kế tiếp (hoặc hết chunk).
    for head, body in (("", logged), (heading, rest)):
        pos = chunk_text.find(body) if body else -1
        if pos < 0:
            continue
        number = re.match(r"(\d+)\.", body)
        end = chunk_text.find(f"\n{int(number.group(1)) + 1}.", pos) if number else -1
        piece = chunk_text[pos : end if end >= 0 else len(chunk_text)]
        return f"{head}\n{piece}" if head else piece
    return None


_DROPPED_RE = re.compile(r"bỏ (\d+) đoạn cuối vì vượt ngân sách token")


def _dropped_by_generator(row: dict[str, Any]) -> int:
    """Số đoạn cuối generate đã bỏ (đọc từ `warnings` của dòng run), 0 nếu không có cảnh báo.

    Không cắt thêm `context`: generate đã bỏ chúng khỏi `context` của state (xem `generate.py`),
    nên judge đã thấy đúng những gì generator thấy; cắt lần nữa sẽ mất đoạn đang dùng.
    """
    total = 0
    for warning in row.get("warnings") or []:
        match = _DROPPED_RE.search(str(warning))
        if match:
            total += int(match.group(1))
    return total


def _passages_of(
    row: dict[str, Any], chunks: ChunkLookup, context_chars: int
) -> tuple[list[dict[str, str]], ContextSource, bool, int]:
    """Các đoạn giữ lại theo thứ tự run: đoạn làm vượt ngân sách bị cắt, các đoạn sau bị bỏ."""
    built: list[dict[str, str]] = []
    sources: set[str] = set()
    mismatch = 0
    used = 0
    truncated = False
    used_keys: dict[str, int] = {}
    for ctx in row.get("context") or []:
        passage_id = ctx.get("passage_id") or ""
        logged = ctx.get("text") or ""
        resolved = resolve_passage(passage_id, chunks) if passage_id else None
        full = _match_logged(resolved[0], logged) if resolved is not None else None
        if resolved is not None and full is not None:
            text, meta_chunk = full, resolved[1]
            source = "chunks"
        elif logged:
            # Dòng đầu lấy metadata của chunk cùng văn bản dù chunk không khớp text: ngày ban hành
            # và hiệu lực là của cả văn bản, không phụ thuộc chunk nào khớp
            text, meta_chunk = logged, resolved[1] if resolved else None
            source = "log"
            mismatch += resolved is not None
        else:
            continue
        citation = ctx.get("citation") or (meta_chunk.citation if meta_chunk else passage_id)
        value = f"{_header(citation, meta_chunk)}\n{text.strip()}"
        if used + len(value) > context_chars:
            truncated = True
            room = context_chars - used
            if room > 0:
                value = value[:room]
                built.append(_entry(passage_id, ctx, value, used_keys))
                sources.add(source)
            break
        used += len(value)
        built.append(_entry(passage_id, ctx, value, used_keys))
        sources.add(source)
    if not sources:
        label: ContextSource = "none"
    elif len(sources) > 1:
        label = "mixed"
    else:
        label = "chunks" if "chunks" in sources else "log"
    return built, label, truncated, mismatch


def _entry(
    passage_id: str, ctx: dict[str, Any], value: str, used_keys: dict[str, int]
) -> dict[str, str]:
    base = _passage_key(passage_id, ctx.get("doc_num"))
    used_keys[base] = used_keys.get(base, 0) + 1
    key = base if used_keys[base] == 1 else f"{base}_{used_keys[base]}"
    return {"id": passage_id, "key": key, "value": value}


def _skip_reason(row: dict[str, Any], question: Question | None) -> SkipReason | None:
    if question is None:
        return "no_question"
    if row.get("error"):
        return "error"
    if row.get("outcome") != "answered" or not (row.get("final_answer") or "").strip():
        return "not_answered"
    if question.group == 4:
        return "group_4"
    if not (question.reference_answer or "").strip():
        return "no_reference"
    return None


def build_items(
    run_path: Path,
    questions_path: Path | Sequence[Path],
    chunks_path: Path,
    *,
    split: Literal["dev", "test", "all"],
    context_chars: int,
) -> tuple[list[JudgeItem], list[SkippedRow]]:
    """Item cho judge và các dòng bị bỏ qua (kèm lý do). Câu ngoài `split` bị lọc im lặng."""
    paths = [questions_path] if isinstance(questions_path, Path) else list(questions_path)
    questions = {q.id: q for path in paths for q in read_questions(path)}
    rows = _read_raw_rows(run_path)
    doc_ids = {
        (ctx.get("passage_id") or "").split(":")[0]
        for row in rows
        for ctx in row.get("context") or []
    }
    chunks = ChunkLookup.load(chunks_path, doc_ids)
    items: list[JudgeItem] = []
    skipped: list[SkippedRow] = []
    for row in rows:
        question = questions.get(row["id"])
        if question is not None and split != "all" and question.split != split:
            continue
        reason = _skip_reason(row, question)
        if reason is not None:
            skipped.append(SkippedRow(id=row["id"], reason=reason))
            continue
        assert question is not None and question.reference_answer is not None
        built, source, truncated, mismatch = _passages_of(row, chunks, context_chars)
        items.append(
            JudgeItem(
                id=question.id,
                group=question.group,
                split=question.split,
                question=question.question,
                answer=row["final_answer"],
                reference_answer=question.reference_answer,
                passages=[b["value"] for b in built],
                passage_ids=[b["id"] for b in built],
                passage_keys=[b["key"] for b in built],
                context_source=source,
                context_truncated=truncated,
                log_mismatch=mismatch,
                dropped_by_generator=_dropped_by_generator(row),
            )
        )
    return items, skipped
