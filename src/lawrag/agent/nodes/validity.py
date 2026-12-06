"""Node `filter_validity` (tất định) của graph agentic.

Đề cương 3.3 node 5: lọc và gắn nhãn hiệu lực hai cấp; điều khoản đã bị sửa đổi/thay thế thì lấy kèm
văn bản thay thế; văn bản mâu thuẫn thì ưu tiên cấp cao hơn, cùng cấp thì ban hành sau, nêu cả hai.

- Có thời điểm áp dụng (`as_of`): giữ văn bản có hiệu lực vào ngày đó (`valid_on`), kể cả nay đã hết
  hiệu lực (kèm cảnh báo); không lấy văn bản thay thế vì người hỏi muốn quy định cũ. Lọc xong rỗng
  thì giữ danh sách gốc kèm cảnh báo, để không mất hết ngữ cảnh. Nguồn để trống ngày hết hiệu lực
  thì dùng ngày suy từ văn bản thay trực tiếp (`Passage.eff_end`, processing/validity.inferred_eff_to).
- Không có `as_of`: bỏ đoạn đã chết hoặc chưa có hiệu lực; Điều/văn bản bị thay thế bởi văn bản có
  trong kho thì tìm thêm đoạn của văn bản mới (tối đa `MAX_REPLACEMENT_DOCS` văn bản).
- Mâu thuẫn: node đứng trước rerank nên không sắp xếp (rerank sẽ xếp đè); `generate` thấy loại văn
  bản và ngày ban hành trong nhãn từng đoạn, quy tắc 8 của prompt nói cách phân xử.
- Cờ `validity_conflict` của nguồn thành ghi chú, không tự phân xử.
- Văn bản quản trị viên đã ngừng sử dụng (`deps.disabled_doc_ids`, bảng `disabled_documents`) bị
  bỏ ở cả đầu vào (để nhánh "lọc xong rỗng thì giữ danh sách gốc" không đưa chúng trở lại) lẫn
  đầu ra (đoạn của văn bản thay thế tìm thêm), kèm cảnh báo; nên chúng không bao giờ vào ngữ
  cảnh hay trích dẫn.
- `validity_hint` (văn bản cùng tên ban hành sau; hướng dẫn văn bản nay đã hết hiệu lực, suy ở
  `processing/validity.validity_hints`) thành ghi chú "cần kiểm", không loại đoạn; không có `as_of`
  thì `rerank` xếp các đoạn này sau đoạn không bị nghi.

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

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.rerank import unique_passages
from lawrag.agent.nodes.retrieve import query_of
from lawrag.agent.state import State
from lawrag.retrieval.filters import RetrievalFilters, effective_status, valid_on
from lawrag.tools.base import Passage
from lawrag.tools.get_document_status import is_effect_article

log = logging.getLogger(__name__)

DEAD_EFFECTS = frozenset({"expired_total", "obsolete"})
MAX_REPLACEMENT_DOCS = 3
REPLACEMENT_PASSAGES = 2

PROMPT_WARNING_PREFIXES = (
    "không có văn bản nào có hiệu lực vào ngày",
    "đã được thay thế",
    "Câu hỏi chỉ nêu",
)


def _doc(p: Passage) -> str:
    return p.doc_num or p.doc_title


def _where(p: Passage) -> str:
    return f"Điều {p.article_number} {_doc(p)}" if p.article_number else _doc(p)


def _future_effect_article(p: Passage, as_of: date) -> bool:
    """Điều hiệu lực của văn bản bắt đầu có hiệu lực sau ngày hỏi.

    Câu "văn bản cũ hết hiệu lực kể từ ngày văn bản này có hiệu lực" nằm ở văn bản mới, nên với câu
    hỏi "ngày X văn bản nào còn áp dụng" Điều này là căn cứ dù văn bản mới chưa có hiệu lực vào ngày
    X (`get_document_status` trả kèm đúng để trích dẫn được). Buổi đo 07/11, q3-22: bị loại ở đây,
    ngữ cảnh chỉ còn văn bản cũ và `grade_context` chấm không dùng được.
    """
    return (
        p.eff_from is not None and p.eff_from > as_of and is_effect_article(p.article_title, p.text)
    )


def article_key(p: Passage) -> str:
    """Khóa ghi chú cấp Điều; đoạn không có số Điều thì dùng khóa văn bản."""
    return f"{p.doc_id}:{p.article_number}" if p.article_number else p.doc_id


Notes = dict[str, list[str]]


def _add_note(notes: Notes, key: str, text: str) -> None:
    """Thêm ghi chú cho khóa, bỏ ghi chú trùng (nhiều chunk cùng văn bản hoặc cùng Điều)."""
    bucket = notes.setdefault(key, [])
    if text not in bucket:
        bucket.append(text)


def _by_date(passages: list[Passage], as_of: date) -> tuple[list[Passage], list[str], Notes]:
    day = as_of.strftime("%d/%m/%Y")
    # Văn bản trong ứng viên đã có hiệu lực vào ngày hỏi: văn bản cũ bị chúng thay thế thì bỏ
    started = {p.doc_id for p in passages if p.eff_from is not None and p.eff_from <= as_of}
    kept: list[Passage] = []
    warnings: list[str] = []
    notes: Notes = {}
    applicable = 0
    for p in passages:
        if not valid_on(p.eff_from, p.eff_end, as_of):
            if _future_effect_article(p, as_of):
                kept.append(p)
                _add_note(
                    notes,
                    article_key(p),
                    f"{_where(p)} là điều về hiệu lực của văn bản chưa có hiệu lực vào ngày {day} "
                    f"(có hiệu lực từ ngày {p.eff_from:%d/%m/%Y}): chỉ dùng làm căn cứ về ngày bắt "
                    "đầu hiệu lực và văn bản bị thay thế, không áp dụng quy định khác của văn bản "
                    "này vào ngày đó",
                )
            continue
        if p.superseded_by_doc_id and p.superseded_by_doc_id in started:
            continue
        applicable += 1
        kept.append(p)
        if p.superseded_by_doc_id and p.eff_end is not None:
            _add_note(
                notes,
                p.doc_id,
                f"{_doc(p)} còn áp dụng vào ngày {day}, bị văn bản khác thay thế từ ngày "
                f"{p.eff_end:%d/%m/%Y}",
            )
        elif p.superseded_by_doc_id:
            _add_note(
                notes,
                p.doc_id,
                f"{_doc(p)} đã bị thay thế nhưng không rõ ngày; cần kiểm văn bản áp dụng vào ngày "
                f"{day}",
            )
        if p.eff_effect in DEAD_EFFECTS:
            if p.eff_end is None:
                text = (
                    f"quy định tại thời điểm {day}: {_doc(p)} đã hết hiệu lực nhưng nguồn không "
                    "ghi ngày hết hiệu lực"
                )
            else:
                # Nói rõ văn bản áp dụng được vào ngày hỏi: "quy định tại thời điểm X: Y nay đã hết
                # hiệu lực" bị mô hình đọc thành Y hết hiệu lực vào ngày X rồi trả no_basis (01/11:
                # q3-16, q3-18, q3-24; 07/11: h3-01, h3-02)
                text = (
                    f"quy định tại thời điểm {day}: {_doc(p)} có hiệu lực vào ngày đó nên áp dụng "
                    f"được cho câu hỏi; nay đã hết hiệu lực (từ ngày {p.eff_end:%d/%m/%Y})"
                )
            _add_note(notes, p.doc_id, text)
        if p.article_eff_effect in DEAD_EFFECTS:
            _add_note(
                notes,
                article_key(p),
                f"quy định tại thời điểm {day}: {_where(p)} về sau đã bị sửa đổi hoặc bãi bỏ, kho "
                "không có ngày cụ thể",
            )
    if not applicable and passages:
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


def _drop_disabled(
    passages: list[Passage], disabled: frozenset[str]
) -> tuple[list[Passage], list[str]]:
    """Bỏ đoạn của văn bản đang ngừng sử dụng; trả các đoạn còn lại và tên văn bản đã bỏ."""
    if not disabled:
        return passages, []
    dropped = [_doc(p) for p in passages if p.doc_id in disabled]
    return [p for p in passages if p.doc_id not in disabled], dropped


def filter_validity(state: State, deps: AgentDeps) -> dict[str, Any]:
    """Lọc hiệu lực cho `retrieved`, ghi `validated` cho rerank, `validity_notes` và `warnings`."""
    # Lượt đo tắt cờ này (run_baseline) để danh sách ngừng dùng trên trang quản trị không đổi số đo
    disabled = deps.disabled_doc_ids() if deps.settings.disabled_docs_enabled else frozenset()
    passages, dropped = _drop_disabled(unique_passages(state.get("retrieved") or []), disabled)
    as_of = state.get("as_of")
    if as_of is not None:
        kept, warnings, notes = _by_date(passages, as_of)
    else:
        kept, warnings, notes = _current(passages, deps, query_of(state))
    kept, dropped_after = _drop_disabled(kept, disabled)
    if dropped or dropped_after:
        names = ", ".join(dict.fromkeys([*dropped, *dropped_after]))
        warnings.append(f"bỏ qua văn bản đang ngừng sử dụng: {names}")
    for p in kept:
        if p.validity_conflict:
            _add_note(
                notes,
                p.doc_id,
                f"dữ liệu hiệu lực của {_doc(p)} trên nguồn mâu thuẫn; trạng thái nêu ra cần người "
                "dùng kiểm lại",
            )
        if p.validity_hint:
            _add_note(notes, p.doc_id, f"cần kiểm hiệu lực: {p.validity_hint}")
    return {
        "validated": kept,
        "warnings": list(dict.fromkeys(warnings)),
        # Khóa có nhiều ghi chú thì nối bằng "; "
        "validity_notes": {key: "; ".join(texts) for key, texts in notes.items()},
    }
