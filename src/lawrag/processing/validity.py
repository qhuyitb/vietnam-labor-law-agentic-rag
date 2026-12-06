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
3. Câu chữ của văn bản mới trong kho (`processing/text_relations.py`, deviation #50): "thay thế /
   bãi bỏ / ... hết hiệu lực" kèm số hiệu. Loại cả văn bản dùng như cạnh mã 12 khi suy văn bản bị
   thay thế (bù cạnh nguồn bỏ sót, phân biệt bãi bỏ toàn bộ với mã 1); loại một phần thành sự kiện
   cấp Điều/Khoản `source="text"`.

`superseded_by` trỏ tới văn bản **cuối** chuỗi thay thế (văn bản đang áp dụng), còn ngày văn bản
hết hiệu lực là ngày văn bản thay **trực tiếp** nó có hiệu lực. Nguồn hay để trống `effTo` của văn bản
đã bị thay (122/2015, 141/2017, 157/2018, 90/2019 lương tối thiểu vùng), nên câu hỏi theo thời điểm
coi chúng còn hiệu lực mãi. `inferred_eff_to` suy ngày đó, ghi riêng, không ghi đè `effTo` của nguồn
(soát mẫu ở docs/notes/eff-to-review.md).

Ngoài ra `validity_hints` gắn cảnh báo, **không loại** văn bản, cho hai trường hợp không có căn cứ
chắc: (B) có văn bản cùng loại, cùng cơ quan, tên gần trùng, ban hành sau và đang có hiệu lực (không tính cùng một văn bản nguồn đăng hai lần); (C) văn bản hướng dẫn
(cạnh mã 9) một văn bản nay đã hết hiệu lực — văn bản hướng dẫn không tự chết theo văn bản được
hướng dẫn, nên chỉ nhắc kiểm lại; văn bản của chế độ mới (có hiệu lực từ ngày văn bản kia hết hiệu
lực, hay chính nó thay văn bản kia) không tính. Cạnh "căn cứ ban hành" (mã 3) không dùng: văn bản đang có hiệu
lực rất hay lấy căn cứ là luật cũ (thử trên kho 23/10: 196 cảnh báo, phần lớn sai).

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

from lawrag.docnum import normalize_doc_num
from lawrag.processing.relations import Relation, incoming
from lawrag.processing.text_relations import TextRelation, incoming_text
from lawrag.processing.validity_overrides import (
    is_false_successor_hint,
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
    # Dấu hiệu nguồn từng nhập sai nhưng trạng thái hiện tại không mâu thuẫn: chỉ ghi vào danh sách
    # cho người duyệt, không gắn cờ `validity_conflict` (`check_review_notes`)
    review_notes: list[str] = field(default_factory=list)
    # Văn bản đã thay thế văn bản này, khi đủ điều kiện ở `superseded_by` (cạnh mã 12 hoặc câu chữ
    # "thay thế / bãi bỏ / hết hiệu lực" của văn bản mới, kiểm được)
    superseded_by_doc_id: str | None = None
    # Cảnh báo hiệu lực không đủ chắc để loại văn bản (tín hiệu B, C), đưa vào prompt để nhắc kiểm
    hints: list[str] = field(default_factory=list)
    # Ngày hết hiệu lực suy từ văn bản thay trực tiếp khi nguồn để trống `effTo` (`inferred_eff_to`),
    # và văn bản cho ra ngày đó
    eff_to_inferred: date | None = None
    eff_to_inferred_by: str | None = None
    # Văn bản thay trực tiếp văn bản đã chết này (`direct_replacer`), có cả khi nguồn đã ghi `effTo`;
    # khác `superseded_by_doc_id` là văn bản cuối chuỗi
    replaced_directly_by: str | None = None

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

    return conflicts


def check_review_notes(doc: JsonDict, history: JsonDict) -> list[str]:
    """Dấu hiệu dữ liệu nguồn từng bị nhập sai, cho người duyệt; không phải mâu thuẫn hiện tại.

    Nguồn từng ghi hết hiệu lực toàn bộ rồi sửa lại (ca Bộ luật Lao động 2019). Trạng thái hiện tại
    mà lệch cạnh quan hệ thì `check_conflicts` đã bắt; ở đây chỉ còn lần nhập sai đã được sửa, nên
    không gắn cờ: cờ trên văn bản trung tâm thành ghi chú "cần kiểm lại" ở phần lớn câu hỏi.
    """
    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        effect = eff_status(code).effect if code else None
    except UnknownCodeError:
        return []  # mã lạ đã là mâu thuẫn ở `check_conflicts`
    said_dead = any(
        (row.get("content") or "").startswith("HHL")
        and not (row.get("content") or "").startswith("HHL1P")
        for row in history.get("history") or []
    )
    if said_dead and effect not in ("expired_total", None):
        return ["history từng ghi hết hiệu lực toàn bộ nhưng trạng thái hiện tại thì không"]
    return []


DEAD_EFFECTS = ("expired_total", "obsolete")
MAX_CHAIN = 10  # số bước tối đa khi đi theo chuỗi thay thế

# Văn bản thay thế phải đang có hiệu lực thì cạnh "được thay thế" mới đủ tin để coi văn bản cũ đã
# chết. Văn bản thay thế không có trong kho, hoặc chính nó đã hết hiệu lực, thì chỉ gắn cờ mâu thuẫn.
REPLACER_LIVE_EFFECTS = ("in_force", "expired_partial")

# "hết hiệu lực (thi hành) (kể) từ ngày 01 tháng 7 năm 2024": ngày ghi thẳng trong câu chữ
_EXPIRY_DATE_RE = re.compile(
    r"(?i)hết\s+hiệu\s+lực(?:\s+thi\s+hành)?\s+(?:kể\s+)?từ\s+ngày\s+(\d{1,2})\s*"
    r"(?:tháng\s*|[/.-])\s*(\d{1,2})\s*(?:n\w{1,2}m\s*|[/.-])\s*(\d{4})"
)


def partial_in_text(
    source: str, target: str, text_relations: list[TextRelation] | tuple[TextRelation, ...]
) -> bool:
    """Câu chữ của `source` nói về `target` nhưng chỉ bãi bỏ vài Điều hoặc "trừ ...".

    Khi đó cạnh mã 12 của nguồn giữa hai văn bản là nhập sai loại (74/2025/QH15 → 38/2013/QH13,
    18/2023/TT-BCT → 09/2017/TT-BCT): không coi `source` thay cả `target`. Câu chữ không nhắc gì
    thì vẫn tin cạnh như trước.
    """
    mine = [r for r in text_relations if r.source_doc_id == source and r.target_doc_id == target]
    return bool(mine) and not any(r.whole for r in mine)


def superseded_by(
    doc: JsonDict,
    relations: list[Relation],
    corpus_effects: dict[str, str | None],
    *,
    today: date | None = None,
    issue_dates: dict[str, date | None] | None = None,
    text_relations: list[TextRelation] | tuple[TextRelation, ...] = (),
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

    `text_relations`: câu chữ của văn bản mới nói thay thế, bãi bỏ toàn bộ hay cho hết hiệu lực
    văn bản này (deviation #50). Qua cùng các rào trên, trừ một chỗ: văn bản nói câu đó nay đã hết
    hiệu lực thì văn bản này vẫn chết (NĐ 90/2019 hết hiệu lực theo NĐ 38/2022, NĐ 38/2022 lại bị
    NĐ 74/2024 thay), nên đi tiếp theo chuỗi thay thế tới văn bản còn hiệu lực; chuỗi đứt thì trả
    văn bản cuối cùng tìm được. Văn bản chưa có hiệu lực thì không tính. Cạnh mã 12 cũng trả văn
    bản cuối chuỗi (NĐ 141/2017 → 157/2018 → ... → 293/2025), như `get_document_status`.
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
        if partial_in_text(replacer, doc_id, text_relations):
            return False
        replacer_issued = dates.get(replacer)
        return not (issued and replacer_issued and replacer_issued < issued)

    def issued_after(replacer: str) -> bool:
        replacer_issued = dates.get(replacer)
        return not (issued and replacer_issued and replacer_issued < issued)

    def text_successors(target: str) -> list[str]:
        return sorted(
            r.source_doc_id
            for r in incoming_text(text_relations, target, whole=True)
            if corpus_effects.get(r.source_doc_id) in (*REPLACER_LIVE_EFFECTS, *DEAD_EFFECTS)
        )

    def follow(replacer: str) -> str:
        """Đi theo chuỗi thay thế (cạnh mã 12 hoặc câu chữ) tới văn bản cuối chuỗi. Không dừng ở
        văn bản nguồn ghi "còn hiệu lực" mà vẫn có văn bản thay nó (NĐ 141/2017 bị 157/2018 thay)."""
        seen = {doc_id, replacer}
        current = replacer
        for _ in range(MAX_CHAIN):
            successors = [
                *(
                    r.source_doc_id
                    for r in incoming(relations, current, {12})
                    if corpus_effects.get(r.source_doc_id)
                    in (*REPLACER_LIVE_EFFECTS, *DEAD_EFFECTS)
                    and not partial_in_text(r.source_doc_id, current, text_relations)
                ),
                *text_successors(current),
            ]
            successors = sorted({x for x in successors if x not in seen})
            if not successors:
                return current
            live = [x for x in successors if corpus_effects.get(x) in REPLACER_LIVE_EFFECTS]
            current = (live or successors)[0]
            seen.add(current)
        return current

    candidates = {
        follow(r.source_doc_id)
        for r in incoming(relations, doc_id, {12})
        if trusted(r.source_doc_id)
    }
    candidates |= {follow(r) for r in text_successors(doc_id) if issued_after(r)}
    replacers = sorted(
        candidates, key=lambda c: (corpus_effects.get(c) not in REPLACER_LIVE_EFFECTS, c)
    )
    return replacers[0] if replacers else None


def stated_expiry_date(evidence: str) -> date | None:
    """Ngày hết hiệu lực ghi thẳng trong câu ("hết hiệu lực kể từ ngày 01 tháng 7 năm 2024")."""
    m = _EXPIRY_DATE_RE.search(evidence or "")
    if not m:
        return None
    try:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None


def direct_replacer(
    doc: JsonDict,
    relations: list[Relation],
    corpus_effects: dict[str, str | None],
    *,
    eff_froms: dict[str, date | None],
    superseded: str | None,
    text_relations: list[TextRelation] | tuple[TextRelation, ...] = (),
    issue_dates: dict[str, date | None] | None = None,
) -> tuple[date | None, str] | None:
    """Văn bản thay **trực tiếp** văn bản đã chết, kèm ngày văn bản này hết hiệu lực theo nó.

    Chỉ xét văn bản đã chết: bị thay thế (`superseded`, kết quả `superseded_by`) hoặc nguồn ghi
    hết hiệu lực toàn bộ. Văn bản thay trực tiếp là văn bản trong kho có cạnh mã 12 hoặc câu chữ
    thay thế / bãi bỏ / hết hiệu lực cả văn bản trỏ vào văn bản này, qua cùng các rào của
    `superseded_by` (cạnh thay thế lẫn nhau, câu chữ chỉ nói một phần, văn bản thay ban hành trước).
    Ngày lấy theo thứ tự: ngày ghi thẳng trong câu chữ; không có thì ngày có hiệu lực sớm nhất của
    văn bản thay trực tiếp; ngày phải sau ngày có hiệu lực của chính văn bản này. Có văn bản thay mà
    không văn bản nào có ngày dùng được thì trả (None, văn bản đầu tiên theo id). Khác
    `superseded_by` (văn bản cuối chuỗi), có cả khi nguồn đã ghi `effTo`.
    """
    doc_id = str(doc.get("id") or "")
    if superseded is None and corpus_effects.get(doc_id) not in DEAD_EFFECTS:
        return None
    own_from = _as_date(doc.get("effFrom"))
    issued = _as_date(doc.get("issueDate")) or own_from
    dates = issue_dates or {}

    def usable(replacer: str) -> bool:
        if replacer not in corpus_effects:
            return False
        replacer_issued = dates.get(replacer)
        return not (issued and replacer_issued and replacer_issued < issued)

    def after_own(day: date | None) -> bool:
        return day is not None and (own_from is None or day > own_from)

    texts = [
        r for r in incoming_text(text_relations, doc_id, whole=True) if usable(r.source_doc_id)
    ]
    stated = [
        (day, r.source_doc_id) for r in texts if after_own(day := stated_expiry_date(r.evidence))
    ]
    if stated:
        return min(stated)
    replacers = {r.source_doc_id for r in texts}
    replacers |= {
        r.source_doc_id
        for r in incoming(relations, doc_id, {12})
        if usable(r.source_doc_id)
        and not any(e.source_doc_id == doc_id for e in incoming(relations, r.source_doc_id, {12}))
        and not partial_in_text(r.source_doc_id, doc_id, text_relations)
    }
    dated = [(day, replacer) for replacer in replacers if after_own(day := eff_froms.get(replacer))]
    if dated:
        return min(dated)
    return (None, min(replacers)) if replacers else None


def inferred_eff_to(
    doc: JsonDict,
    relations: list[Relation],
    corpus_effects: dict[str, str | None],
    *,
    eff_froms: dict[str, date | None],
    superseded: str | None,
    text_relations: list[TextRelation] | tuple[TextRelation, ...] = (),
    issue_dates: dict[str, date | None] | None = None,
) -> tuple[date, str] | None:
    """Ngày văn bản đã chết hết hiệu lực khi nguồn để trống `effTo`, kèm văn bản cho ra ngày đó
    (`direct_replacer`). Nguồn đã ghi `effTo` thì không suy."""
    if _as_date(doc.get("effTo")):
        return None
    found = direct_replacer(
        doc,
        relations,
        corpus_effects,
        eff_froms=eff_froms,
        superseded=superseded,
        text_relations=text_relations,
        issue_dates=issue_dates,
    )
    if found is None or found[0] is None:
        return None
    return found[0], found[1]


# Ngày ghi rõ trong câu: "hết hiệu lực kể từ ngày 01 tháng 7 năm 2025", "từ ngày 01/7/2025"
_STATED_FROM_RE = re.compile(
    r"(?i)\btừ\s+ngày\s+(\d{1,2})\s*(?:tháng\s*|[/.-])\s*(\d{1,2})\s*(?:n\w{1,2}m\s*|[/.-])\s*(\d{4})"
)


def stated_from_date(evidence: str) -> date | None:
    """Ngày "(kể) từ ngày dd tháng mm năm yyyy" đầu tiên trong câu; None nếu câu không ghi ngày cụ
    thể ("kể từ ngày Nghị định này có hiệu lực") hoặc ngày không hợp lệ."""
    m = _STATED_FROM_RE.search(evidence)
    if not m:
        return None
    day, month, year = (int(g) for g in m.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def text_statuses(
    doc_id: str,
    text_relations: list[TextRelation] | tuple[TextRelation, ...],
    corpus_effects: dict[str, str | None],
    issue_dates: dict[str, date | None] | None = None,
    issued: date | None = None,
    eff_froms: dict[str, date | None] | None = None,
) -> list[ArticleStatusRow]:
    """Sự kiện cấp Điều/Khoản từ câu chữ "Bãi bỏ Điều 17 của Thông tư số X", "khoản 2 Điều 5 ...
    hết hiệu lực". Chỉ tin khi văn bản nói câu đó đang có hiệu lực và ban hành sau văn bản này.

    `event_date` là ngày ghi rõ trong câu nếu có, không thì ngày có hiệu lực của văn bản nói câu đó
    (`eff_froms`): điều khoản thi hành thường viết "hết hiệu lực kể từ ngày Nghị định này có hiệu
    lực". Ngày này suy ra chứ không lấy từ nguồn nên `is_legal_date` vẫn là False."""
    rows: list[ArticleStatusRow] = []
    dates = issue_dates or {}
    starts = eff_froms or {}
    for rel in incoming_text(text_relations, doc_id, whole=False):
        if rel.kind != "repeal_provisions":
            continue
        if corpus_effects.get(rel.source_doc_id) not in REPLACER_LIVE_EFFECTS:
            continue
        source_issued = dates.get(rel.source_doc_id)
        if issued and source_issued and source_issued < issued:
            continue
        event_date = stated_from_date(rel.evidence) or starts.get(rel.source_doc_id)
        for article, clause in rel.provisions:
            rows.append(
                ArticleStatusRow(
                    doc_id=doc_id,
                    status_code="TEXT",
                    effect="expired_total",
                    provision_text=rel.evidence[:200],
                    article_number=article,
                    clause_number=clause,
                    event_date=event_date,
                    source_doc_id=rel.source_doc_id,
                    source="text",
                    is_legal_date=False,
                )
            )
    return rows


@dataclass(frozen=True)
class CorpusDoc:
    """Thông tin cấp văn bản của mọi văn bản trong kho, đủ để suy tín hiệu B và C."""

    doc_id: str
    doc_num: str | None
    title: str
    doc_type: str | None
    agency: str | None
    issue_date: date | None
    effect: str | None
    superseded: bool = False
    # Cho cờ C: ngày có hiệu lực, ngày hết hiệu lực (effTo của nguồn) và văn bản đã thay văn bản này
    eff_from: date | None = None
    eff_to: date | None = None
    replaced_by: str | None = None

    @property
    def name(self) -> str:
        return self.doc_num or self.title[:80]

    @property
    def live(self) -> bool:
        return self.effect in REPLACER_LIVE_EFFECTS and not self.superseded


GUIDANCE_CODE = 9  # cạnh "được quy định chi tiết, hướng dẫn thi hành": source hướng dẫn target
TITLE_SIMILARITY = 0.8
# Văn bản sửa đổi có tên na ná nhau qua các năm nhưng cùng sống song song, không suy B cho chúng
_AMENDING_TITLE_RE = re.compile(r"(?i)sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|đính\s+chính")
_TITLE_PREFIX_RE = re.compile(r"(?i)^.*?\bsố\s+\S+\s+")


def title_tokens(title: str) -> frozenset[str]:
    """Từ của tên văn bản, bỏ phần "Nghị định số 90/2019/NĐ-CP" ở đầu và dấu câu."""
    body = _TITLE_PREFIX_RE.sub("", title, count=1)
    return frozenset(re.findall(r"[^\W\d_]+", body.casefold()))


def similar_titles(a: str, b: str) -> bool:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= TITLE_SIMILARITY


def validity_hints(
    doc_id: str, relations: list[Relation], corpus: dict[str, CorpusDoc]
) -> list[str]:
    """Cảnh báo B và C cho văn bản đang được coi là còn hiệu lực; rỗng nếu không có."""
    me = corpus.get(doc_id)
    if me is None or not me.live:
        return []
    hints: list[str] = []
    # B. Văn bản cùng loại, cùng cơ quan, tên gần trùng, ban hành sau, đang có hiệu lực
    if me.issue_date and not _AMENDING_TITLE_RE.search(me.title):
        newer = [
            other
            for other in corpus.values()
            if other.doc_id != doc_id
            and other.live
            and not _same_number(me, other)
            and other.doc_type == me.doc_type
            and other.agency == me.agency
            and other.issue_date
            and other.issue_date > me.issue_date
            and not _AMENDING_TITLE_RE.search(other.title)
            and similar_titles(me.title, other.title)
            and not is_false_successor_hint(doc_id, other.doc_id)
        ]
        if newer:
            latest = max(newer, key=lambda d: (d.issue_date, d.doc_id))
            hints.append(
                f"{me.name} có thể đã được thay bởi {latest.name} (cùng loại, cùng cơ quan, tên "
                f"gần trùng, ban hành {latest.issue_date:%d/%m/%Y}); nguồn không ghi quan hệ thay "
                "thế, cần kiểm còn hiệu lực không"
            )
    # C. Hướng dẫn (cạnh mã 9) văn bản nay đã hết hiệu lực
    dead = sorted(
        {
            r.target_doc_id
            for r in relations
            if r.source_doc_id == doc_id
            and r.reference_type == GUIDANCE_CODE
            and (target := corpus.get(r.target_doc_id)) is not None
            and (target.effect in DEAD_EFFECTS or target.superseded)
            and not _new_regime(me, target)
        }
    )
    if dead:
        names = ", ".join(corpus[d].name for d in dead[:2])
        hints.append(
            f"{me.name} hướng dẫn {names}, nay đã hết hiệu lực; văn bản này chỉ còn áp dụng nếu "
            "chưa bị bãi bỏ và không trái quy định mới, cần kiểm"
        )
    return hints


def _new_regime(me: CorpusDoc, target: CorpusDoc) -> bool:
    """`me` là văn bản của chế độ mới chứ không phải hướng dẫn cũ còn sót của `target`: có hiệu lực
    từ ngày `target` hết hiệu lực trở đi (69/2020/QH14 với 72/2006/QH11), hoặc chính nó thay
    `target` (20/2021/TT-BLĐTBXH với 35/2017/TT-BLĐTBXH). Thiếu ngày thì không suy."""
    if target.replaced_by == me.doc_id:
        return True
    return bool(me.eff_from and target.eff_to and me.eff_from >= target.eff_to)


def _same_number(a: CorpusDoc, b: CorpusDoc) -> bool:
    """Cùng một văn bản nguồn đăng hai id (73/2008/TT-BTC, 170/2009/TT-BTC...)."""
    return bool(a.doc_num and b.doc_num) and normalize_doc_num(a.doc_num) == normalize_doc_num(
        b.doc_num
    )


def build_validity(
    doc: JsonDict,
    history: JsonDict,
    relations: list[Relation],
    *,
    today: date | None = None,
    corpus_effects: dict[str, str | None] | None = None,
    issue_dates: dict[str, date | None] | None = None,
    text_relations: list[TextRelation] | tuple[TextRelation, ...] = (),
    corpus_docs: dict[str, CorpusDoc] | None = None,
    eff_froms: dict[str, date | None] | None = None,
) -> ValidityReport:
    """`corpus_effects` (doc_id -> eff_effect của mọi văn bản trong kho) để None thì không suy
    văn bản bị thay thế, chỉ gắn cờ mâu thuẫn như trước. `text_relations` là quan hệ đọc từ câu
    chữ của cả kho; `corpus_docs` (thông tin cấp văn bản cả kho) để None thì không gắn cảnh báo
    B, C; `eff_froms` (doc_id -> ngày có hiệu lực cả kho) để None thì không suy ngày hết hiệu lực."""
    doc = override_document_validity(doc)
    doc_id = str(doc.get("id") or "")
    status = doc.get("effStatus") or {}
    report = ValidityReport(
        doc_id=doc_id,
        doc_num=doc.get("docNum"),
        eff_status_code=status.get("code") if isinstance(status, dict) else None,
        statuses=article_statuses(doc_id, history),
        conflicts=check_conflicts(doc, history, relations, today=today),
        review_notes=check_review_notes(doc, history),
        superseded_by_doc_id=(
            superseded_by(
                doc,
                relations,
                corpus_effects,
                today=today,
                issue_dates=issue_dates,
                text_relations=text_relations,
            )
            if corpus_effects is not None
            else None
        ),
    )
    if corpus_effects is not None and eff_froms is not None:
        found = direct_replacer(
            doc,
            relations,
            corpus_effects,
            eff_froms=eff_froms,
            superseded=report.superseded_by_doc_id,
            text_relations=text_relations,
            issue_dates=issue_dates,
        )
        if found:
            day, report.replaced_directly_by = found
            if day is not None and not _as_date(doc.get("effTo")):
                report.eff_to_inferred, report.eff_to_inferred_by = day, found[1]
    if corpus_effects is not None:
        issued = _as_date(doc.get("issueDate")) or _as_date(doc.get("effFrom"))
        report.statuses.extend(
            text_statuses(
                doc_id, text_relations, corpus_effects, issue_dates, issued, eff_froms=eff_froms
            )
        )
    if corpus_docs is not None and report.superseded_by_doc_id is None:
        report.hints = validity_hints(doc_id, relations, corpus_docs)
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
