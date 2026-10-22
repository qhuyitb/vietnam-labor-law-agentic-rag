"""Node `filter_validity` (tất định) và node tạm `detect_as_of` của graph agentic.

Đề cương 3.3 node 5: lọc và gắn nhãn hiệu lực hai cấp; điều khoản đã bị sửa đổi/thay thế thì lấy kèm
văn bản thay thế; văn bản mâu thuẫn thì ưu tiên cấp cao hơn, cùng cấp thì ban hành sau, nêu cả hai.

- Có thời điểm áp dụng (`as_of`): giữ văn bản có hiệu lực vào ngày đó (`valid_on`), kể cả nay đã hết
  hiệu lực (kèm cảnh báo); không lấy văn bản thay thế vì người hỏi muốn quy định cũ. Lọc xong rỗng
  thì giữ danh sách gốc kèm cảnh báo, để không mất hết ngữ cảnh.
- Không có `as_of`: bỏ đoạn đã chết hoặc chưa có hiệu lực; Điều/văn bản bị thay thế bởi văn bản có
  trong kho thì tìm thêm đoạn của văn bản mới (tối đa `MAX_REPLACEMENT_DOCS` văn bản).
- Mâu thuẫn: node đứng trước rerank nên không sắp xếp (rerank sẽ xếp đè); `generate` thấy loại văn
  bản và ngày ban hành trong nhãn từng đoạn, quy tắc 8 của prompt nói cách phân xử.
- Cờ `validity_conflict` của nguồn thành ghi chú, không tự phân xử.

Hai loại cảnh báo:
- Ghi chú cấp đoạn (`validity_notes`): gắn với văn bản (khóa `doc_id`) hoặc Điều (khóa
  `doc_id:article_number`, nhiều Khoản cùng Điều chỉ một ghi chú). `generate` chỉ đưa vào prompt
  ghi chú của đoạn thật sự còn trong ngữ cảnh sau rerank và cắt token, để mô hình không phải nêu lại
  cảnh báo của đoạn nó không thấy.
- Cảnh báo cấp câu hỏi (`warnings`): rỗng sau lọc, văn bản thay thế, độ chính xác của `as_of`; các
  tiền tố trong `PROMPT_WARNING_PREFIXES` được `generate` đưa vào prompt.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from lawrag.agent.as_of import extract_as_of_detail
from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.rerank import unique_passages
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State
from lawrag.retrieval.filters import RetrievalFilters, effective_status, valid_on
from lawrag.tools.base import Passage

log = logging.getLogger(__name__)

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
    "không có văn bản nào có hiệu lực vào ngày",
    "đã được thay thế",
    "Câu hỏi chỉ nêu",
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


def article_key(p: Passage) -> str:
    """Khóa ghi chú cấp Điều; đoạn không có số Điều thì dùng khóa văn bản."""
    return f"{p.doc_id}:{p.article_number}" if p.article_number else p.doc_id


Notes = dict[str, list[str]]


def _add_note(notes: Notes, key: str, text: str) -> None:
    """Thêm ghi chú cho khóa, bỏ ghi chú trùng (nhiều chunk cùng văn bản hoặc cùng Điều)."""
    bucket = notes.setdefault(key, [])
    if text not in bucket:
        bucket.append(text)


def detect_as_of(state: State) -> dict[str, Any]:
    """Node tạm: ghi thời điểm áp dụng đọc được từ câu hỏi (sẽ thay bằng `intake`).

    Câu hỏi chỉ nêu năm hoặc tháng thì thêm cảnh báo hệ thống đã lấy ngày đầu năm/đầu tháng.
    """
    detail = extract_as_of_detail(query_of(state))
    if detail is None:
        return {"as_of": None}
    as_of, precision = detail
    out: dict[str, Any] = {"as_of": as_of}
    if precision == "year":
        out["warnings"] = [
            f"Câu hỏi chỉ nêu năm {as_of.year}; hệ thống áp dụng quy định có hiệu lực ngày "
            f"01/01/{as_of.year}. Nếu quy định thay đổi trong năm, cần nêu ngày cụ thể."
        ]
    elif precision == "month":
        out["warnings"] = [
            f"Câu hỏi chỉ nêu tháng {as_of.month}/{as_of.year}; hệ thống áp dụng quy định có hiệu "
            f"lực ngày 01/{as_of.month:02d}/{as_of.year}."
        ]
    return out


def _by_date(passages: list[Passage], as_of: date) -> tuple[list[Passage], list[str], Notes]:
    day = as_of.strftime("%d/%m/%Y")
    # Văn bản trong ứng viên đã có hiệu lực vào ngày hỏi: văn bản cũ bị chúng thay thế thì bỏ
    started = {p.doc_id for p in passages if p.eff_from is not None and p.eff_from <= as_of}
    kept: list[Passage] = []
    warnings: list[str] = []
    notes: Notes = {}
    for p in passages:
        if not valid_on(p.eff_from, p.eff_to, as_of):
            continue
        if p.superseded_by_doc_id and p.superseded_by_doc_id in started:
            continue
        kept.append(p)
        if p.superseded_by_doc_id:
            _add_note(
                notes,
                p.doc_id,
                f"{_doc(p)} đã bị thay thế nhưng không rõ ngày; cần kiểm văn bản áp dụng vào ngày "
                f"{day}",
            )
        if p.eff_effect in DEAD_EFFECTS:
            if p.eff_to is None:
                text = (
                    f"quy định tại thời điểm {day}: {_doc(p)} đã hết hiệu lực nhưng nguồn không "
                    "ghi ngày hết hiệu lực"
                )
            else:
                text = f"quy định tại thời điểm {day}: {_doc(p)} nay đã hết hiệu lực"
            _add_note(notes, p.doc_id, text)
        if p.article_eff_effect in DEAD_EFFECTS:
            where = f"Điều {p.article_number} {_doc(p)}" if p.article_number else _doc(p)
            _add_note(
                notes,
                article_key(p),
                f"quy định tại thời điểm {day}: {where} về sau đã bị sửa đổi hoặc bãi bỏ, kho "
                "không có ngày cụ thể",
            )
    if not kept and passages:
        warnings.append(f"không có văn bản nào có hiệu lực vào ngày {day} trong kết quả tìm")
        kept = list(passages)
    return kept, warnings, notes


def _target(p: Passage) -> tuple[str, RetrievalFilters] | None:
    """Văn bản thay thế của đoạn và bộ lọc để tìm nó.

    `superseded_by_doc_id` là id văn bản; `repealed_by_doc_id` trên dữ liệu thật là số hiệu
    ("21/2024/NĐ-CP"), nên có "/" thì lọc theo số hiệu, không thì theo id.
    """
    if p.superseded_by_doc_id:
        return p.superseded_by_doc_id, RetrievalFilters(doc_ids=[p.superseded_by_doc_id])
    if p.repealed_by_doc_id:
        target = p.repealed_by_doc_id
        if "/" in target:
            return target, RetrievalFilters(doc_nums=[target])
        return target, RetrievalFilters(doc_ids=[target])
    return None


def _replacements(
    deps: AgentDeps, p: Passage, target: str, filters: RetrievalFilters, query: str, seen: set[str]
) -> tuple[list[Passage], str]:
    old = _doc(p)
    try:
        result = deps.retriever.candidates(p.article_title or query, filters=filters)
    except Exception:  # lỗi truy xuất không được làm hỏng bước lọc
        log.warning("không tra được văn bản thay thế %s của %s", target, old, exc_info=True)
        return [], f"đã được thay thế: không tra được văn bản thay thế của {old} (lỗi truy xuất)"
    out: list[Passage] = []
    names: list[str] = []
    for hit in result.hits:
        name = hit.chunk.metadata.doc_num or hit.chunk.metadata.doc_title
        if name not in names:
            names.append(name)
        if len(out) < REPLACEMENT_PASSAGES and hit.chunk.chunk_id not in seen:
            seen.add(hit.chunk.chunk_id)
            out.append(Passage.from_hit(hit))
    if not result.hits:
        label = target if filters.doc_nums else f"văn bản id {target}"
        return [], f"đã được thay thế: {old} bởi {label} chưa có trong kho"
    if not out:
        return [], f"đã được thay thế: {old} bởi {', '.join(names)} (đã có trong ngữ cảnh)"
    new = ", ".join(dict.fromkeys(_doc(r) for r in out))
    return out, f"đã được thay thế: {old} bởi {new}"


def _current(
    passages: list[Passage], deps: AgentDeps, query: str
) -> tuple[list[Passage], list[str], Notes]:
    kept: list[Passage] = []
    warnings: list[str] = []
    notes: Notes = {}
    seen = {p.passage_id for p in passages}
    targets: set[str] = set()
    for p in passages:
        status = effective_status(p)
        dead = (
            status in DEAD_EFFECTS
            or status == "not_yet_in_force"
            or p.superseded_by_doc_id is not None
        )
        if not dead:
            if status == "suspended":
                _add_note(notes, p.doc_id, f"đang bị đình chỉ hoặc tạm ngưng: {_doc(p)}")
            kept.append(p)
            continue
        found = _target(p)
        if found is None or found[0] in targets or len(targets) == MAX_REPLACEMENT_DOCS:
            continue
        targets.add(found[0])
        extra, note = _replacements(deps, p, found[0], found[1], query, seen)
        kept.extend(extra)  # ngay sau vị trí đoạn bị thay, để chạy không rerank cũng không bị cắt
        warnings.append(note)
    return kept, warnings, notes


def filter_validity(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Lọc hiệu lực cho `retrieved`, ghi `validated` cho rerank, `validity_notes` và `warnings`."""
    passages = unique_passages(state.get("retrieved") or [])
    as_of = state.get("as_of")
    if as_of is not None:
        kept, warnings, notes = _by_date(passages, as_of)
    else:
        kept, warnings, notes = _current(passages, deps, query_of(state))
    for p in kept:
        if p.validity_conflict:
            _add_note(
                notes,
                p.doc_id,
                f"dữ liệu hiệu lực của {_doc(p)} trên nguồn mâu thuẫn; trạng thái nêu ra cần người "
                "dùng kiểm lại",
            )
    return {
        "validated": kept,
        "warnings": list(dict.fromkeys(warnings)),
        # Khóa có nhiều ghi chú thì nối bằng "; "
        "validity_notes": {key: "; ".join(texts) for key, texts in notes.items()},
    }
