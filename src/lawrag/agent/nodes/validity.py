"""Node `filter_validity` (tất định) và node tạm `detect_as_of` của graph agentic.

Đề cương 3.3 node 5: lọc và gắn nhãn hiệu lực hai cấp; điều khoản đã bị sửa đổi/thay thế thì lấy kèm
văn bản thay thế; văn bản mâu thuẫn thì ưu tiên cấp cao hơn, cùng cấp thì ban hành sau, nêu cả hai.

- Có thời điểm áp dụng (`as_of`): giữ văn bản có hiệu lực vào ngày đó (`valid_on`), kể cả nay đã hết
  hiệu lực (kèm cảnh báo); không lấy văn bản thay thế vì người hỏi muốn quy định cũ. Lọc xong rỗng
  thì giữ danh sách gốc kèm cảnh báo, để không mất hết ngữ cảnh.
- Không có `as_of`: bỏ đoạn đã chết hoặc chưa có hiệu lực; Điều/văn bản bị thay thế bởi văn bản có
  trong kho thì tìm thêm đoạn của văn bản mới (tối đa `MAX_REPLACEMENT_DOCS` văn bản).
- Mâu thuẫn: node đứng trước rerank nên không sắp xếp (rerank sẽ xếp đè). Ngữ cảnh có nhiều cấp văn
  bản thì ghi một cảnh báo chung; `generate` thấy loại văn bản và ngày ban hành trong nhãn từng đoạn.
- Cờ `validity_conflict` của nguồn thành cảnh báo, không tự phân xử.

Cảnh báo gộp theo văn bản (nhiều chunk cùng văn bản chỉ một dòng). Các tiền tố trong
`PROMPT_WARNING_PREFIXES` được `generate` đưa vào prompt.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from lawrag.agent.as_of import extract_as_of
from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.rerank import unique_passages
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State
from lawrag.retrieval.filters import LIVE_EFFECTS, RetrievalFilters, valid_on
from lawrag.tools.base import Passage

# Thứ bậc văn bản quy phạm (Luật Ban hành VBQPPL), số nhỏ là cao hơn; khớp theo tiền tố.
DOC_TYPE_RANK: dict[str, int] = {
    "Hiến pháp": 0,
    "Bộ luật": 1,
    "Luật": 1,
    "Nghị quyết": 2,
    "Pháp lệnh": 2,
    "Lệnh": 3,
    "Nghị định": 4,
    "Quyết định": 5,
    "Thông tư": 6,
    "Chỉ thị": 7,
}
UNKNOWN_RANK = 9
DEAD_EFFECTS = frozenset({"expired_total", "obsolete"})
MAX_REPLACEMENT_DOCS = 3
REPLACEMENT_PASSAGES = 2

PROMPT_WARNING_PREFIXES = (
    "quy định tại thời điểm",
    "không có văn bản nào có hiệu lực vào ngày",
    "đã được thay thế",
    "dữ liệu hiệu lực của",
    "đang bị đình chỉ",
    "ngữ cảnh có văn bản ở nhiều cấp",
)
_HIERARCHY_NOTE = (
    "ngữ cảnh có văn bản ở nhiều cấp: hai quy định khác nhau về cùng một việc thì văn bản cấp cao "
    "hơn được áp dụng, cùng cấp thì văn bản ban hành sau; câu trả lời nêu cả hai căn cứ"
)


def legal_rank(doc_type: str | None) -> int:
    """Thứ bậc pháp lý của loại văn bản (khớp tiền tố, "Thông tư liên tịch" là "Thông tư")."""
    if not doc_type:
        return UNKNOWN_RANK
    lowered = doc_type.lower()
    for name, rank in DOC_TYPE_RANK.items():
        if lowered.startswith(name.lower()):
            return rank
    return UNKNOWN_RANK


def _doc(p: Passage) -> str:
    return p.doc_num or p.doc_title


def detect_as_of(state: State) -> dict[str, Any]:
    """Node tạm: ghi thời điểm áp dụng đọc được từ câu hỏi (sẽ thay bằng `intake`)."""
    return {"as_of": extract_as_of(query_of(state))}


def _by_date(passages: list[Passage], as_of: date) -> tuple[list[Passage], list[str]]:
    day = as_of.strftime("%d/%m/%Y")
    kept: list[Passage] = []
    warnings: list[str] = []
    for p in passages:
        if not valid_on(p.eff_from, p.eff_to, as_of):
            continue
        kept.append(p)
        if p.eff_effect in DEAD_EFFECTS:
            if p.eff_to is None:
                warnings.append(
                    f"quy định tại thời điểm {day}: {_doc(p)} đã hết hiệu lực nhưng nguồn không ghi "
                    "ngày hết hiệu lực"
                )
            else:
                warnings.append(f"quy định tại thời điểm {day}: {_doc(p)} nay đã hết hiệu lực")
        if p.article_eff_effect in DEAD_EFFECTS:
            warnings.append(
                f"quy định tại thời điểm {day}: {p.citation} về sau đã bị sửa đổi hoặc bãi bỏ, kho "
                "không có ngày cụ thể"
            )
    if not kept and passages:
        warnings.append(f"không có văn bản nào có hiệu lực vào ngày {day} trong kết quả tìm")
        kept = list(passages)
    return kept, warnings


def _status(p: Passage) -> str | None:
    """Hiệu lực áp cho đoạn: văn bản đã chết thì theo văn bản, không thì cấp Điều nếu có."""
    if p.eff_effect not in LIVE_EFFECTS:
        return p.eff_effect
    return p.article_eff_effect or p.eff_effect


def _replacements(
    deps: AgentDeps, p: Passage, target: str, seen: set[str]
) -> tuple[list[Passage], str | None]:
    query = p.article_title or p.text[:200]
    try:
        result = deps.retriever.candidates(query, filters=RetrievalFilters(doc_ids=[target]))
    except Exception as exc:  # lỗi truy xuất không được làm hỏng bước lọc
        return [], f"đã được thay thế: {_doc(p)}, không tìm được văn bản thay thế ({exc})"
    out: list[Passage] = []
    for hit in result.hits:
        if len(out) == REPLACEMENT_PASSAGES:
            break
        if hit.chunk.chunk_id not in seen:
            seen.add(hit.chunk.chunk_id)
            out.append(Passage.from_hit(hit))
    if not out:
        return [], f"đã được thay thế: {_doc(p)} bởi văn bản id {target} chưa có trong kho"
    return out, f"đã được thay thế: {_doc(p)} → {', '.join(_doc(r) for r in out)}"


def _current(passages: list[Passage], deps: AgentDeps) -> tuple[list[Passage], list[str]]:
    kept: list[Passage] = []
    warnings: list[str] = []
    seen = {p.passage_id for p in passages}
    targets: dict[str, Passage] = {}
    for p in passages:
        status = _status(p)
        dead = status in DEAD_EFFECTS or status == "not_yet_in_force"
        target = p.repealed_by_doc_id or p.superseded_by_doc_id
        if target and target not in targets and len(targets) < MAX_REPLACEMENT_DOCS:
            targets[target] = p
        if dead:
            continue
        if status == "suspended":
            warnings.append(f"đang bị đình chỉ hoặc tạm ngưng: {_doc(p)}")
        kept.append(p)
    for target, p in targets.items():
        extra, note = _replacements(deps, p, target, seen)
        kept.extend(extra)
        if note:
            warnings.append(note)
    return kept, warnings


def filter_validity(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Lọc và gắn cảnh báo hiệu lực cho `retrieved`, ghi `validated` cho rerank."""
    passages = unique_passages(state.get("retrieved") or [])
    as_of = state.get("as_of")
    if as_of is not None:
        kept, warnings = _by_date(passages, as_of)
    else:
        kept, warnings = _current(passages, deps)
    for p in kept:
        if p.validity_conflict:
            warnings.append(
                f"dữ liệu hiệu lực của {_doc(p)} trên nguồn mâu thuẫn; trạng thái nêu ra cần người "
                "dùng kiểm lại"
            )
    if len({legal_rank(p.doc_type) for p in kept}) > 1:
        warnings.append(_HIERARCHY_NOTE)
    return {"validated": kept, "warnings": list(dict.fromkeys(warnings))}
