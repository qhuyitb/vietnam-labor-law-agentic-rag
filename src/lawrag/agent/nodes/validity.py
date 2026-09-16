"""Node `filter_validity` (tất định): gắn nhãn hiệu lực hai cấp, loại điều khoản đã chết, tự lấy văn bản thay thế.

Là node chứ không phải tool vì đây là bước bảo đảm độ tin cậy: nếu để LLM tự chọn thì chính bước
này sẽ bị bỏ qua. Ba việc:

1. Hiệu lực áp dụng cho từng đoạn = cấp Điều nếu có, không thì cấp văn bản (cùng quy tắc với
   `retrieval/filters.py`). Đoạn đã hết hiệu lực toàn bộ bị loại, trừ khi câu hỏi nhắm vào quá
   khứ (`needs_history`), khi đó giữ lại kèm nhãn để câu trả lời nói rõ "đã hết hiệu lực từ...".
2. Điều đã bị bãi bỏ / thay thế bởi một văn bản **có trong kho**: tìm luôn quy định thay thế trong
   văn bản đó (theo tiêu đề Điều) và đưa vào ngữ cảnh, để Agent không phải tốn một vòng nữa.
3. Xung đột giữa hai văn bản cùng nói về một việc: văn bản cấp cao hơn thắng, cùng cấp thì ban
   hành sau thắng, và **nêu cả hai** — node này không tự bỏ bên thua, chỉ sắp đoạn theo thứ bậc và
   ghi cảnh báo để `generate` trình bày đúng.

Cờ `validity_conflict` của nguồn (ca Luật BHXH 41/2024) được đẩy thành cảnh báo, không tự phân xử.

Có thời điểm áp dụng (`as_of`) thì bước 1 và 2 đổi: giữ văn bản có hiệu lực vào ngày đó theo khoảng
`eff_from`/`eff_to`, loại văn bản chưa có hoặc đã hết hiệu lực vào ngày đó, không tìm quy định thay
thế (người hỏi muốn quy định cũ). Đoạn nay đã hết hiệu lực vẫn giữ và gắn cảnh báo để câu trả lời
nói rõ là quy định tại thời điểm hỏi. Điều có hiệu lực riêng bị bãi bỏ mà không rõ ngày thì giữ kèm
cảnh báo, vì kho không lưu ngày sửa đổi cấp Điều.
"""

from __future__ import annotations

from lawrag.agent.deps import AgentDeps
from lawrag.agent.state import State
from lawrag.retrieval.filters import LIVE_EFFECTS, RetrievalFilters, valid_on
from lawrag.tools.base import Passage

# Thứ bậc văn bản quy phạm pháp luật (Luật Ban hành VBQPPL 2015, Điều 4), số nhỏ là cao hơn.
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
    "Thông tư liên tịch": 6,
    "Văn bản hợp nhất": 7,
}
UNKNOWN_RANK = 9
DEAD_EFFECTS = frozenset({"expired_total", "obsolete"})
MAX_REPLACEMENTS = 3


def legal_rank(doc_type: str | None) -> int:
    if not doc_type:
        return UNKNOWN_RANK
    for name, rank in DOC_TYPE_RANK.items():
        if doc_type.lower().startswith(name.lower()):
            return rank
    return UNKNOWN_RANK


def effective_status(p: Passage) -> str | None:
    return p.article_eff_effect or p.eff_effect


def is_live(p: Passage) -> bool:
    return effective_status(p) in LIVE_EFFECTS


def _replacements(deps: AgentDeps, dead: Passage, seen: set[str]) -> list[Passage]:
    """Quy định thay thế trong văn bản đã bãi bỏ Điều này, nếu văn bản đó có trong kho."""
    if not dead.repealed_by_doc_id or deps.tools.retriever is None:
        return []
    query = dead.article_title or dead.text[:120]
    filters = RetrievalFilters(doc_ids=[dead.repealed_by_doc_id], validity="in_force")
    try:
        hits = deps.tools.retriever.search(query, filters=filters)
    except Exception:  # noqa: BLE001 - lỗi truy xuất không được làm hỏng bước lọc
        return []
    out = []
    for h in hits[:MAX_REPLACEMENTS]:
        if h.chunk.chunk_id in seen:
            continue
        seen.add(h.chunk.chunk_id)
        out.append(Passage.from_hit(h))
    return out


def _filter_as_of(state: State) -> State:
    """Nhánh có thời điểm áp dụng: lọc theo khoảng ngày cấp văn bản, không tìm quy định thay thế."""
    as_of = state["as_of"]
    day = as_of.strftime("%d/%m/%Y")
    seen: set[str] = set()
    kept: list[Passage] = []
    warnings: list[str] = []
    for p in state.get("retrieved", []):
        if p.chunk_id in seen:
            continue
        seen.add(p.chunk_id)
        if not valid_on(p.eff_from, p.eff_to, as_of):
            label = "chưa có hiệu lực" if p.eff_from and p.eff_from > as_of else "đã hết hiệu lực"
            warnings.append(f"Bỏ {p.citation}: {label} vào ngày {day}")
            continue
        if p.validity_conflict:
            warnings.append(
                f"Dữ liệu hiệu lực của {p.doc_title} {p.doc_num or ''} trên nguồn mâu thuẫn; "
                "trạng thái hiệu lực nêu ra cần được người dùng kiểm lại."
            )
        if p.eff_effect in DEAD_EFFECTS:
            warnings.append(
                f"{p.citation} là quy định có hiệu lực vào ngày {day}, nay đã hết hiệu lực."
            )
        if p.article_eff_effect in DEAD_EFFECTS:
            warnings.append(
                f"{p.citation} nay đã bị sửa đổi hoặc bãi bỏ nhưng kho không có ngày cụ thể; "
                f"cần kiểm lại nội dung áp dụng vào ngày {day}."
            )
        kept.append(p)
    kept.sort(key=lambda p: legal_rank(p.doc_type))
    return State(context=kept, warnings=warnings)


def filter_validity(state: State, deps: AgentDeps) -> State:
    if state.get("as_of") is not None:
        return _filter_as_of(state)
    needs_history = state.get("needs_history", False)
    seen: set[str] = set()
    kept: list[Passage] = []
    warnings: list[str] = []

    for p in state.get("retrieved", []):
        if p.chunk_id in seen:
            continue
        seen.add(p.chunk_id)
        status = effective_status(p)

        if p.validity_conflict:
            warnings.append(
                f"Dữ liệu hiệu lực của {p.doc_title} {p.doc_num or ''} trên nguồn mâu thuẫn; "
                "trạng thái hiệu lực nêu ra cần được người dùng kiểm lại."
            )

        if status in DEAD_EFFECTS or status == "not_yet_in_force":
            if needs_history:
                kept.append(p)
                continue
            label = "chưa có hiệu lực" if status == "not_yet_in_force" else "đã hết hiệu lực"
            note = f"Bỏ {p.citation}: {label}"
            replacements = _replacements(deps, p, seen)
            if replacements:
                note += f"; thay bằng {', '.join(r.citation for r in replacements)}"
                kept.extend(replacements)
            elif p.repealed_by_doc_id:
                note += f"; văn bản thay thế (id {p.repealed_by_doc_id}) chưa có trong kho"
            warnings.append(note)
            continue

        if status in ("suspended", "suspended_partial"):
            warnings.append(f"{p.citation} đang bị ngưng hiệu lực (một phần hoặc toàn bộ)")
        kept.append(p)

    # Thứ bậc: cao hơn lên trước; cùng bậc giữ thứ tự truy xuất (rerank sẽ xếp lại theo liên quan)
    kept.sort(key=lambda p: legal_rank(p.doc_type))
    ranks = {legal_rank(p.doc_type) for p in kept}
    if len(ranks) > 1:
        warnings.append(
            "Ngữ cảnh có văn bản ở nhiều cấp; khi hai quy định khác nhau về cùng một việc, văn bản "
            "cấp cao hơn được áp dụng, cùng cấp thì văn bản ban hành sau; câu trả lời phải nêu cả hai."
        )
    return State(context=kept, warnings=warnings)
