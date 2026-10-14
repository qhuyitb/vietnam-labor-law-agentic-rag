"""Suy hiệu lực ở cấp Điều và phát hiện mâu thuẫn trong dữ liệu hiệu lực của nguồn.

Vì sao cần bước này: `effStatus` của nguồn chỉ nói trạng thái **cả văn bản**. Với văn bản "hết
hiệu lực một phần" thì `effTo` là rỗng và không trường nào nói Điều nào đã chết. Muốn trả lời
đúng câu hỏi nhóm 3 (hiệu lực) thì phải xuống tới cấp Điều.

Hai nguồn dữ liệu, ghi rõ nguồn nào ở cột `source` để khâu đánh giá phân biệt được dữ liệu chắc
chắn với dữ liệu suy luận:

1. `history[].expiryProvisions` — nguồn nói thẳng, dạng chuỗi "Khoản 3, Điều 9, Mục 3, Chương II".
   Chắc chắn nhất, nhưng chỉ khoảng một phần tư văn bản hết hiệu lực một phần có dữ liệu này.
2. Cạnh quan hệ chiều vào mã 1/5/6/10/11/12 — biết **ai** tác động nhưng chưa biết tác động vào
   Điều nào. Ghi lại ở mức văn bản để bước sau đọc nội dung văn bản sửa đổi mà suy tiếp.

Hai cái bẫy của `history` đã xử lý ở đây:

- `createdDate` chỉ là ngày pháp lý khi `createdBy == "Job"`. Dòng do `Admin` nhập mang thời điểm
  gõ dữ liệu, có văn bản năm 2006 mà dòng ban hành ghi năm 2025. Cột `is_legal_date` đánh dấu.
- Mã có hậu tố `HHL1P1..4` chưa rõ nghĩa chữ số cuối, chỉ tin phần tiền tố (xem `vbpl/vocab.py`).
  Điều khoản nêu tên chỉ bị coi là chết hẳn với mã đã kiểm chứng (`PROMOTING_CODES`), và không
  bao giờ khi chuỗi nêu tới Điểm: chết một Điểm không làm chết cả Khoản hay cả Điều.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from lawrag.processing.relations import Relation, incoming
from lawrag.processing.validity_overrides import (
    is_overridden_admin_expiry,
    override_document_validity,
)
from lawrag.vbpl.vocab import (
    HISTORY_DATE_CODES,
    VALIDITY_CODES,
    UnknownCodeError,
    eff_status,
)

JsonDict = dict[str, Any]

WHOLE_DOCUMENT = "Toàn bộ văn bản"
_ARTICLE_RE = re.compile(r"Điều\s+(\d+[a-zA-Z]?)")
_CLAUSE_RE = re.compile(r"Khoản\s+(\d+[a-zA-Z]?)")
_POINT_RE = re.compile(r"Điểm\s+([a-zà-ỹ]+)", re.IGNORECASE)

# Một Luật hết hiệu lực toàn bộ sau chưa đầy ngần này ngày kể từ khi có hiệu lực là bất thường.
SHORT_LIFE_DAYS = 400
LAW_TYPES = ("Luật", "Bộ luật", "Hiến pháp", "Pháp lệnh")


@dataclass
class ArticleStatusRow:
    """Một sự kiện hiệu lực ở cấp Điều (hoặc cấp văn bản khi nguồn ghi 'Toàn bộ văn bản')."""

    doc_id: str
    status_code: str
    effect: str
    provision_text: str | None = None
    article_number: str | None = None
    clause_number: str | None = None
    event_date: date | None = None
    source_doc_id: str | None = None
    source: str = "history"
    is_legal_date: bool = True

    def as_row(self) -> JsonDict:
        return {
            "doc_id": self.doc_id,
            "status_code": self.status_code,
            "effect": self.effect,
            "provision_text": self.provision_text,
            "article_number": self.article_number,
            "clause_number": self.clause_number,
            "event_date": self.event_date.isoformat() if self.event_date else None,
            "source_doc_id": self.source_doc_id,
            "source": self.source,
            "is_legal_date": self.is_legal_date,
        }


@dataclass
class ValidityReport:
    doc_id: str
    doc_num: str | None
    eff_status_code: str | None
    statuses: list[ArticleStatusRow] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    # Văn bản đã thay thế văn bản này, khi đủ điều kiện ở `superseded_by` (cạnh mã 12 kiểm được)
    superseded_by_doc_id: str | None = None

    @property
    def has_conflict(self) -> bool:
        return bool(self.conflicts)


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "")).date()
    except ValueError:
        return None


# Mã "một phần" nói về cả văn bản. Với chính điều khoản được nêu tên trong `expiryProvisions`,
# sự kiện đó là trọn vẹn: "hết hiệu lực một phần" kèm "Điều 12" nghĩa là Điều 12 đã hết hiệu lực.
_PROVISION_EFFECT = {"expired_partial": "expired_total", "suspended_partial": "suspended"}
PARTIAL_EFFECTS = frozenset(_PROVISION_EFFECT)

# Chỉ nâng lên "trọn vẹn" với mã đã kiểm chứng nghĩa. HHL1P1/2/4 chưa rõ chữ số cuối nói gì
# (có 99 dòng HHL1P1 kèm số Điều), nên giữ hiệu lực "một phần" cho tới khi khảo sát xong.
PROMOTING_CODES = frozenset({"HHL1P", "HHL1P3", "TNHL1P"})


def provision_effect(document_effect: str, code: str, text: str) -> str:
    """Hiệu lực của chính điều khoản được nêu tên, suy từ mã trạng thái ghi cho cả văn bản.

    Chỉ nâng "một phần" thành "trọn vẹn" khi chuỗi nêu tới Điều, mã nằm trong `PROMOTING_CODES`,
    và chuỗi không nêu Điểm: "Điểm c, Khoản 1, Điều 5" chỉ chết một Điểm, Khoản 1 vẫn sống.
    """
    article, _ = parse_provision(text)
    if not article or code not in PROMOTING_CODES or names_point(text):
        return document_effect
    return _PROVISION_EFFECT.get(document_effect, document_effect)


def parse_provision(text: str) -> tuple[str | None, str | None]:
    """Tách số Điều và số Khoản từ chuỗi kiểu "Khoản 3, Điều 9, Mục 3, Chương II"."""
    article = _ARTICLE_RE.search(text or "")
    clause = _CLAUSE_RE.search(text or "")
    return (article.group(1) if article else None, clause.group(1) if clause else None)


def names_point(text: str) -> bool:
    """Chuỗi điều khoản có nêu tới Điểm không, kiểu "Điểm c, Khoản 1, Điều 5"."""
    return bool(_POINT_RE.search(text or ""))


def _expiry_texts(row: JsonDict) -> list[str]:
    raw = row.get("expiryProvisions")
    if not raw:
        return []
    if isinstance(raw, str):
        return [raw]
    if isinstance(raw, list):
        out = []
        for item in raw:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                value = item.get("name") or item.get("content") or item.get("provision")
                if value:
                    out.append(str(value))
        return out
    return []


def article_statuses(doc_id: str, history: JsonDict) -> list[ArticleStatusRow]:
    """Đọc history của một văn bản thành các sự kiện hiệu lực cấp Điều."""
    rows: list[ArticleStatusRow] = []
    for row in history.get("history") or []:
        if is_overridden_admin_expiry(doc_id, row):
            continue
        code = (row.get("content") or "").strip()
        if not code or code in HISTORY_DATE_CODES:
            continue  # mốc ngày, không phải sự kiện hiệu lực
        try:
            status = eff_status(code)
        except UnknownCodeError:
            continue  # câu tiếng Việt tự do, không phải mã; bỏ qua chứ không đoán
        is_legal = (row.get("createdBy") or "") == "Job"
        event_date = _as_date(row.get("createdDate")) if is_legal else None
        source_doc = row.get("sourceDocumentName")

        texts = _expiry_texts(row)
        if not texts:
            rows.append(
                ArticleStatusRow(
                    doc_id=doc_id,
                    status_code=code,
                    effect=status.effect,
                    event_date=event_date,
                    source_doc_id=source_doc,
                    is_legal_date=is_legal,
                )
            )
            continue
        for text in texts:
            article, clause = parse_provision(text)
            rows.append(
                ArticleStatusRow(
                    doc_id=doc_id,
                    status_code=code,
                    effect=provision_effect(status.effect, code, text),
                    provision_text=text,
                    article_number=article,
                    clause_number=clause,
                    event_date=event_date,
                    source_doc_id=source_doc,
                    is_legal_date=is_legal,
                )
            )
    return rows


def check_conflicts(
    doc: JsonDict, history: JsonDict, relations: list[Relation], *, today: date | None = None
) -> list[str]:
    """Đối chiếu ba nguồn hiệu lực, trả về danh sách mâu thuẫn để người duyệt.

    Không tự sửa dữ liệu: nguồn là cơ quan nhà nước, mình chỉ có quyền đánh dấu và báo cáo.
    """
    doc_id = str(doc.get("id") or "")
    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        effect = eff_status(code).effect if code else None
    except UnknownCodeError:
        return [f"mã hiệu lực lạ: {code!r}"]

    doc_type = doc.get("docType") or {}
    type_name = doc_type.get("name") if isinstance(doc_type, dict) else str(doc_type or "")
    eff_from, eff_to = _as_date(doc.get("effFrom")), _as_date(doc.get("effTo"))
    killers = incoming(relations, doc_id, {1, 12})  # bị bãi bỏ hoặc bị thay thế
    changers = incoming(relations, doc_id, set(VALIDITY_CODES))
    conflicts: list[str] = []

    if effect == "expired_total" and not killers:
        conflicts.append("ghi hết hiệu lực toàn bộ nhưng không có văn bản nào bãi bỏ hoặc thay thế")
    # Văn bản thay thế đã ban hành nhưng chưa tới ngày có hiệu lực: nguồn ghi sẵn `effTo` ở tương
    # lai và để "còn hiệu lực" là đúng (TT 17/2025/TT-BNV lúc snapshot 24/09, hết hiệu lực 01/10).
    scheduled = bool(eff_to and today and eff_to > today)
    if effect == "in_force" and killers and not scheduled:
        names = ", ".join(r.source_doc_id for r in killers[:3])
        conflicts.append(f"ghi còn hiệu lực nhưng đã có văn bản bãi bỏ hoặc thay thế ({names})")
    if effect == "expired_partial" and not changers:
        conflicts.append("ghi hết hiệu lực một phần nhưng không có cạnh quan hệ nào giải thích")
    if effect == "in_force" and eff_to and today and eff_to < today:
        conflicts.append(f"ghi còn hiệu lực nhưng ngày hết hiệu lực {eff_to} đã qua")
    if eff_from and eff_to and eff_to < eff_from:
        conflicts.append(f"ngày hết hiệu lực {eff_to} trước ngày có hiệu lực {eff_from}")

    # Heuristic: một Luật chết yểu chỉ sau vài tháng gần như chắc chắn là nhập sai quan hệ.
    if (
        effect == "expired_total"
        and type_name in LAW_TYPES
        and eff_from
        and eff_to
        and (eff_to - eff_from).days < SHORT_LIFE_DAYS
    ):
        conflicts.append(
            f"{type_name} chỉ có hiệu lực {(eff_to - eff_from).days} ngày "
            f"({eff_from} đến {eff_to}), nghi nhập sai loại quan hệ"
        )

    # Nguồn từng ghi hết hiệu lực toàn bộ rồi sửa lại: dấu hiệu dữ liệu đã bị nhập sai một lần.
    said_dead = any(
        (row.get("content") or "").startswith("HHL")
        and not (row.get("content") or "").startswith("HHL1P")
        for row in history.get("history") or []
    )
    if said_dead and effect not in ("expired_total", None):
        conflicts.append(
            "history từng ghi hết hiệu lực toàn bộ nhưng trạng thái hiện tại thì không"
        )

    return conflicts


# Văn bản thay thế phải đang có hiệu lực thì cạnh "được thay thế" mới đủ tin để coi văn bản cũ đã
# chết. Văn bản thay thế không có trong kho, hoặc chính nó đã hết hiệu lực, thì chỉ gắn cờ mâu thuẫn.
REPLACER_LIVE_EFFECTS = ("in_force", "expired_partial")


def superseded_by(
    doc: JsonDict,
    relations: list[Relation],
    corpus_effects: dict[str, str | None],
    *,
    today: date | None = None,
    issue_dates: dict[str, date | None] | None = None,
) -> str | None:
    """Văn bản đã thay thế `doc`, nếu cạnh đó đủ tin để loại `doc` khỏi tìm kiếm mặc định.

    Nguồn hay ghi "còn hiệu lực" cho văn bản đã bị thay (NĐ 27/2014 sau NĐ 145/2020), nhưng chính
    cạnh quan hệ của nguồn cũng có lúc sai (Luật BHXH 41/2024, deviation #4). Nên chỉ tin cạnh
    **mã 12** ("được thay thế", thay cả văn bản) khi văn bản thay thế có trong kho
    (`corpus_effects`) và đang có hiệu lực. Mã 1 ("bị bãi bỏ") có thể chỉ bãi bỏ một phần nên
    không dùng. Văn bản có `effTo` ở tương lai là đã lên lịch hết hiệu lực, hôm nay vẫn còn.

    Chỉ áp cho văn bản mà nguồn ghi còn sống. Văn bản nguồn đã ghi hết hiệu lực thì bộ lọc đã loại
    sẵn, gắn thêm "bị X thay thế" chỉ thêm rủi ro từ cạnh sai: Luật BHXH 41/2024 có cạnh mã 12 tới
    Luật Việc làm 2025, đúng là lỗi của nguồn.

    Hai rào nữa cho cạnh mã 12 nhập sai: cặp văn bản có cạnh mã 12 trỏ vào nhau thì bỏ cả hai cạnh;
    văn bản thay thế ban hành trước văn bản bị thay (`issue_dates`, ngày ban hành hoặc ngày có hiệu
    lực) thì không tin. Thiếu ngày ở một bên thì vẫn tin cạnh như trước.
    """
    doc_id = str(doc.get("id") or "")
    if corpus_effects.get(doc_id) not in REPLACER_LIVE_EFFECTS:
        return None
    eff_to = _as_date(doc.get("effTo"))
    if eff_to and today and eff_to > today:
        return None
    issued = _as_date(doc.get("issueDate")) or _as_date(doc.get("effFrom"))
    dates = issue_dates or {}

    def trusted(replacer: str) -> bool:
        if corpus_effects.get(replacer) not in REPLACER_LIVE_EFFECTS:
            return False
        if any(r.source_doc_id == doc_id for r in incoming(relations, replacer, {12})):
            return False  # hai văn bản thay thế lẫn nhau: nguồn nhập sai
        replacer_issued = dates.get(replacer)
        return not (issued and replacer_issued and replacer_issued < issued)

    replacers = sorted(
        r.source_doc_id for r in incoming(relations, doc_id, {12}) if trusted(r.source_doc_id)
    )
    return replacers[0] if replacers else None


def build_validity(
    doc: JsonDict,
    history: JsonDict,
    relations: list[Relation],
    *,
    today: date | None = None,
    corpus_effects: dict[str, str | None] | None = None,
    issue_dates: dict[str, date | None] | None = None,
) -> ValidityReport:
    """`corpus_effects` (doc_id -> eff_effect của mọi văn bản trong kho) để None thì không suy
    văn bản bị thay thế, chỉ gắn cờ mâu thuẫn như trước."""
    doc = override_document_validity(doc)
    doc_id = str(doc.get("id") or "")
    status = doc.get("effStatus") or {}
    report = ValidityReport(
        doc_id=doc_id,
        doc_num=doc.get("docNum"),
        eff_status_code=status.get("code") if isinstance(status, dict) else None,
        statuses=article_statuses(doc_id, history),
        conflicts=check_conflicts(doc, history, relations, today=today),
        superseded_by_doc_id=(
            superseded_by(doc, relations, corpus_effects, today=today, issue_dates=issue_dates)
            if corpus_effects is not None
            else None
        ),
    )
    # Cạnh chiều vào nhóm thay đổi hiệu lực: biết ai tác động, chưa biết vào Điều nào
    for relation in incoming(relations, doc_id, set(VALIDITY_CODES)):
        report.statuses.append(
            ArticleStatusRow(
                doc_id=doc_id,
                status_code=f"REL{relation.reference_type}",
                effect="expired_partial" if relation.reference_type in (10, 6) else "expired_total",
                provision_text=None,
                source_doc_id=relation.source_doc_id,
                source="amending_edge",
                is_legal_date=False,
            )
        )
    return report
