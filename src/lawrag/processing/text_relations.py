"""Quan hệ hiệu lực đọc từ câu chữ của văn bản mới: "thay thế", "bãi bỏ", "hết hiệu lực".

Vì sao cần: cạnh quan hệ của nguồn thiếu ở nhiều văn bản (NĐ 38/2022 thay NĐ 90/2019, NĐ 153/2016
thay NĐ 122/2015 đều không có cạnh), và cạnh mã 1 ("bị bãi bỏ") không nói bãi bỏ cả văn bản hay vài
Điều. Chính văn bản mới thì nói rõ ở điều khoản thi hành:

    "Nghị định số 90/2019/NĐ-CP ngày 15 tháng 11 năm 2019 ... hết hiệu lực kể từ ngày ..."
    "Thông tư này ... thay thế Thông tư số 17/2010/TT-BTP ngày ..."
    "Bãi bỏ toàn bộ 14 văn bản ... sau đây: 1. Thông tư số 08/2013/TT-BLĐTBXH ngày ..."
    "Bãi bỏ khoản 7 Điều 15 và Phụ lục I kèm theo của Nghị định số 128/2025/NĐ-CP ..."

Module này là hàm thuần trên văn bản đã parse: không gọi mạng, không đọc file. Nó chỉ nhận một số
hiệu khi số hiệu đó **mở đầu một vế câu** (ngay sau động từ, đầu câu, đầu mục liệt kê, sau "và"
hay ";"), không nhận số hiệu nằm trong phần mô tả của văn bản khác ("Thông tư ... hướng dẫn Nghị
định số 46/2013/NĐ-CP ..."). Phần nằm giữa động từ và số hiệu quyết định loại quan hệ:

- trống (hoặc chỉ "cho", "toàn bộ", "các") → cả văn bản (`replace` / `repeal` / `expire`);
- chỉ gồm Điều, Khoản → một phần, ghi đúng Điều/Khoản (`repeal_provisions`); Điểm, Phụ lục, Mẫu,
  cụm từ thì bỏ qua (chết một Điểm không làm chết cả Khoản);
- chỉ gồm phần của văn bản mà không ra Điều/Khoản nào chết (Điểm, Phụ lục, Mục, Bảng, cụm từ,
  "một số điều") → `partial`: văn bản không chết, không Điều nào chết, chỉ để không tin cạnh mã 12
  "thay cả văn bản" của nguồn giữa hai văn bản (`validity.partial_in_text`);
- còn chữ khác ("mức lương tối thiểu chung quy định tại") → không nhận.

Mục liệt kê dưới dòng dẫn ("... các điều khoản sau đây hết hiệu lực thi hành:") có thể mở đầu bằng
phần của văn bản thay vì số hiệu ("c) Khoản 2 Điều 3; các khoản 1, 3 Điều 7 ... của Nghị định số
135/2020/NĐ-CP", NĐ 158/2025): đọc như trên, không bỏ qua mục đó.

"Hết hiệu lực ..., trừ ..." hay "thay thế ... trừ Phụ lục IV" là chết gần hết nhưng không trọn, ghi
`whole_except` để báo cáo chứ không dùng để loại văn bản. Số hiệu được giữ tới một mốc ("Điều 4
Nghị định số X tiếp tục thực hiện cho đến khi Luật Y hết hiệu lực") không nhận: có "tiếp tục" hay
"(cho) đến khi" giữa số hiệu và "hết hiệu lực" thì cụm đó là của văn bản khác. Số hiệu đứng sau "và" chỉ được nhận là vế
mới khi phần mô tả của văn bản đứng trước không nhắc văn bản nào khác ("Thông tư số A hướng dẫn Luật
X và Nghị định số B": B thuộc phần mô tả của A, không nhận). Câu "thay thế" kèm Điều/Khoản là thay
nội dung điều khoản (sửa đổi), chỉ ghi `partial`.

Số hiệu không có năm có thể trùng giữa nhiều văn bản ("Nghị quyết số 102/NQ-CP" năm 2018 và năm
2020, "Nghị định số 58/CP" năm 1996 và 1997). Câu thường ghi ngày ngay sau số hiệu ("số X ngày
03 tháng 7 năm 2020"), nên năm đó lệch năm ban hành của văn bản trong kho thì không nhận: đó là văn
bản khác cùng số hiệu (docs/notes/eff-to-review.md). Số hiệu tự chứa năm của câu thì vẫn nhận, vì
khi đó ngày ban hành trong kho mới là chỗ sai (04/2019/TT-BNV ghi ban hành năm 2001).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

TextRelationKind = Literal[
    "replace", "repeal", "expire", "repeal_provisions", "whole_except", "partial"
]
WHOLE_KINDS = frozenset({"replace", "repeal", "expire"})

_TYPES = (
    r"(?:Bộ\s+luật|Luật|Pháp\s+lệnh|Nghị\s+quyết\s+liên\s+tịch|Nghị\s+quyết|Nghị\s+định|"
    r"Quyết\s+định|Chỉ\s+thị|Thông\s+tư\s+liên\s+tịch|Thông\s+tư\s+liên\s+bộ|Thông\s+tư|"
    r"Công\s+văn|công\s+văn)"
)
_NUM = r"(?P<num>\d+[0-9A-Za-zÀ-ỹĐđ/\-]*[0-9A-Za-zÀ-ỹĐđ])"
# "Nghị định số 90/2019/NĐ-CP", "Thông tư liên tịch số 17/2014/TTLT-BLĐTBXH-BTC",
# "Thông tư số 7/LĐTBXH-TT", "Quyết định 1467/2003/QĐ-BGTVT" (thiếu chữ "số")
_MENTION_RE = re.compile(rf"(?P<type>{_TYPES})(?:\s+số)?\s+{_NUM}")
# Luật có tên xen giữa: "Luật Thanh tra số 11/2022/QH15", "Bộ luật Lao động số 10/2012/QH13"
_NAMED_LAW_RE = re.compile(
    rf"(?P<type>Bộ\s+luật|Luật|Pháp\s+lệnh)(?P<name>(?:\s+(?!số\b)[^\s\d,;:.()]+){{1,8}})\s+số\s+{_NUM}"
)
_VERB_RE = re.compile(r"(?i)(thay\s+thế|bãi\s+bỏ|hết\s+hiệu\s+lực)")
# Phần cho phép giữa động từ và số hiệu khi tác động lên cả văn bản
_WHOLE_GAP_RE = re.compile(r"(?i)^[\s,:]*(?:cho\s+)?(?:toàn\s+bộ\s+)?(?:các\s+)?[\s,:]*$")
# Ranh giới vế câu: số hiệu đứng ngay sau đây mới là chủ thể/đối tượng của động từ
_CLAUSE_START_RE = re.compile(r"(?i)(?:^|[;:]|\.\s|^\s*(?:\d+|[a-zđ])[.)]\s*|^\s*-\s*)\s*$")
_AND_END_RE = re.compile(r"(?i)[,\s]*\b(?:và|đồng\s+thời)\s*$")
_ITEM_RE = re.compile(r"^\s*(?:\d+|[a-zđ]|[ivx]+)[.)]\s+|^\s*[-+•]\s+", re.IGNORECASE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.;])\s+(?=[A-ZĐÀ-Ỹ0-9])")
_ARTICLE_RE = re.compile(r"(?i)\bđiều\s+(\d+[a-z]?)\b")
_CLAUSE_RE = re.compile(r"(?i)\bkhoản\s+(\d+[a-z]?)\b")
_POINT_WORDS = re.compile(
    r"(?i)\b(điểm|phụ\s+lục|mẫu|biểu|cụm\s+từ|từ\s+ngữ|chương|mục|phần|tiết)\b"
)
_PROVISION_FILLER_RE = re.compile(
    r"(?i)\b(?:các|quy\s+định|tại|của|và|điều|khoản|kèm\s+theo|ban\s+hành|nội\s+dung|toàn\s+bộ|"
    r"đã\s+được\s+sửa\s+đổi,?\s*bổ\s+sung)\b|[\d,;:.()\s]|[a-z]\b"
)
# Phần của một văn bản (`_partial_head`): Điều, Khoản, Điểm, Phụ lục, cụm từ, "một số điều"...
_PART_RE = re.compile(
    r"(?i)\b(?:điều|khoản|điểm|phụ\s+lục|mục|chương|phần|tiết|bảng|biểu|mẫu|cụm\s+từ|từ\s+ngữ|"
    r"một\s+số\s+(?:điều|khoản|điểm|quy\s+định|nội\s+dung)|một\s+phần)\b"
)
# Chữ nối được phép quanh phần đó; số La Mã (Phụ lục XII, Mục V) và chữ cái của Điểm
_PART_FILLER_RE = re.compile(
    r"(?i)\b(?:các|quy\s+định|tại|của|và|kèm\s+theo|ban\s+hành|nội\s+dung|toàn\s+bộ|"
    r"đã\s+được\s+sửa\s+đổi,?\s*bổ\s+sung|[ivxlc]+|[a-zđ])\b|[\d,;:.()\-\s]"
)
# Cụm từ bị thay hay bãi bỏ nằm trong ngoặc kép: nội dung tự do, không xét
_QUOTED_RE = re.compile(r"“[^”]*”|\"[^\"]*\"")
# Phần có tên riêng đứng đầu: "Bảng 3 tỷ lệ tổn thương ... tại", "Phụ lục II Danh mục ... kèm theo"
_PART_NAMED_RE = re.compile(
    r"(?i)^\s*(?:các\s+)?(?:điểm|phụ\s+lục|mục|chương|phần|tiết|bảng|biểu|mẫu)\b"
)
_PART_LINK_END_RE = re.compile(r"(?i)\b(?:tại|của|kèm\s+theo|thuộc)\s*$")
# Một phần của văn bản đính kèm: "... trong Tiêu chuẩn Vệ sinh lao động ban hành kèm theo"
_PART_OF_ATTACHED_RE = re.compile(r"(?i)\btrong\b.*\bkèm\s+theo\s*$")
# Vế nói văn bản vẫn còn hiệu lực: không dùng chung "hết hiệu lực" của vế sau (`_shared_expire`)
_STILL_VALID_RE = re.compile(r"(?i)hiệu\s+lực|tiếp\s+tục|giữ\s+nguyên|\bvẫn\b")
# Văn bản được giữ tới một mốc: "Điều 4 Nghị định số X tiếp tục thực hiện cho đến khi Luật Y hết
# hiệu lực". "Hết hiệu lực" sau mốc đó là của văn bản khác, số hiệu X vẫn còn hiệu lực
_UNTIL_RE = re.compile(r"(?i)\btiếp\s+tục\b|\bđến\s+khi\b")

# Ngày ghi ngay sau số hiệu: "ngày 03 tháng 7 năm 2020", "ngày 03/7/2020"; nguồn có chỗ gõ "nãm"
_STATED_DATE_RE = re.compile(
    r"(?i)^\s*,?\s*ngày\s+\d{1,2}\s*(?:tháng\s*|[/.-])\s*\d{1,2}\s*(?:n\w{1,2}m\s*|[/.-])\s*(\d{4})"
)

MAX_EVIDENCE_CHARS = 300


@dataclass(frozen=True)
class TextRelation:
    """Văn bản `source_doc_id` (có câu chữ) tác động lên `target_doc_id` theo `kind`."""

    source_doc_id: str
    target_doc_id: str
    kind: TextRelationKind
    target_num: str
    # (số Điều, số Khoản hoặc None) khi kind là repeal_provisions
    provisions: tuple[tuple[str, str | None], ...] = field(default=())
    source_article: str | None = None
    evidence: str = ""

    @property
    def whole(self) -> bool:
        return self.kind in WHOLE_KINDS

    def as_row(self) -> dict:
        return {
            "source_doc_id": self.source_doc_id,
            "target_doc_id": self.target_doc_id,
            "target_num": self.target_num,
            "kind": self.kind,
            "provisions": [list(p) for p in self.provisions],
            "source_article": self.source_article,
            "evidence": self.evidence,
        }


def parse_provisions(text: str) -> tuple[tuple[str, str | None], ...] | None:
    """Điều/Khoản trong đoạn "khoản 1, khoản 2 Điều 1, Điều 2 và khoản 2 Điều 5".

    Trả None nếu đoạn còn chữ khác ngoài Điều/Khoản (cụm từ, Phụ lục, mô tả nội dung), vì khi đó
    không chắc đoạn nói về điều khoản bị bãi bỏ. Mục nào nêu Điểm, Phụ lục, Mẫu thì bỏ qua mục đó.
    Khoản viết trước Điều ("khoản 1, khoản 2 Điều 1") gắn vào Điều đứng sau nó.
    """
    items = [x for x in re.split(r"(?i),|;|\bvà\b", text) if x.strip()]
    # "khoản 4 ... Điều 1" mà số cuối danh sách dính liền Điều: "24 Điều 1" thành "khoản 24 Điều 1"
    items = [re.sub(r"^\s*(\d+[a-z]?)\s+(?=điều\b)", r"khoản \1 ", x, flags=re.I) for x in items]
    out: list[tuple[str, str | None]] = []
    pending: list[str] = []
    # Điểm chưa nói thuộc khoản nào ("điểm d, khoản 2 Điều 4", "các điểm a, b khoản 1 Điều 8"): các mục
    # sau tới khi gặp Khoản/Điều vẫn là Điểm đó, không phải Khoản riêng
    point_open = False
    # mục trước chỉ nêu Điều ("Điều 9, 10, 11") hay Điều kèm Khoản đứng sau ("Điều 5 khoản 1, 2"): số
    # đứng trơ phía sau nối tiếp danh sách Điều hay danh sách Khoản đó
    last_article: str | None = None
    continues: Literal["article", "clause"] | None = None
    for item in items:
        if point_open:
            if _CLAUSE_RE.search(item) or _ARTICLE_RE.search(item):
                point_open = False
                continue
            if re.match(r"(?i)\s*[a-zđ]\b", item):
                continue
            point_open = False
        if _POINT_WORDS.search(item):
            pending, continues = [], None
            point_open = bool(re.search(r"(?i)\bđiểm\b", item)) and not (
                _CLAUSE_RE.search(item) or _ARTICLE_RE.search(item)
            )
            continue
        if _PROVISION_FILLER_RE.sub("", item).strip():
            return None
        clauses = _CLAUSE_RE.findall(item)
        article = _ARTICLE_RE.search(item)
        bare = re.fullmatch(r"(?i)\s*(\d+[a-z]?)\s*(?:của|tại)?\s*", item)
        if bare and pending:
            # "các khoản 4, 5, 6 và 24 Điều 1": số đứng trơ nối tiếp danh sách Khoản
            pending.append(bare.group(1))
            continue
        if bare and continues == "article":
            last_article = bare.group(1)
            out.append((last_article, None))
            continue
        if bare and continues == "clause" and last_article:
            out.append((last_article, bare.group(1)))
            continue
        if article is None:
            pending.extend(clauses)
            continue
        number = article.group(1)
        targets = [*pending, *clauses]
        pending = []
        if targets:
            out.extend((number, c) for c in targets)
        else:
            out.append((number, None))
        last_article = number
        after_article = any(m.start() > article.start() for m in _CLAUSE_RE.finditer(item))
        continues = "article" if not clauses else ("clause" if after_article else None)
    return tuple(dict.fromkeys(out)) or None


def _shared_expire(pieces: list[str]) -> set[int]:
    """Vế liệt kê nối bằng ";" dùng chung "hết hiệu lực" của vế cuối dòng: "Các văn bản: Thông tư A;
    Thông tư B; Mục V Thông tư C, hết hiệu lực kể từ ..." (TT 15/2016/TT-BYT). Vế có động từ riêng,
    hay nói còn hiệu lực ("Thông tư A tiếp tục có hiệu lực;"), thì không dùng chung."""
    shared: set[int] = set()
    for j, piece in enumerate(pieces):
        expire = re.search(r"(?i)hết\s+hiệu\s+lực", piece)
        if not expire or not mentions(piece[: expire.start()]):
            continue
        if _VERB_RE.search(piece[: expire.start()]):
            continue
        k = j - 1
        while (
            k >= 0
            and pieces[k].rstrip().endswith(";")
            and mentions(pieces[k])
            and not _VERB_RE.search(pieces[k])
            and not _STILL_VALID_RE.search(pieces[k])
        ):
            shared.add(k)
            k -= 1
    return shared


def _sentences(article_text: str) -> Iterable[tuple[str, str | None]]:
    """Câu kèm động từ của dòng dẫn liệt kê ("Bãi bỏ ... sau đây:") nếu câu là một mục liệt kê."""
    lines = [line.strip() for line in article_text.split("\n") if line.strip()]
    lead_verb: str | None = None
    for i, line in enumerate(lines):
        is_item = bool(_ITEM_RE.match(line))
        # Dòng không đánh mục chen giữa hai mục, kết thúc bằng ";": nguồn tách một mục làm hai dòng
        # (NĐ 158/2025 Điều 44), vẫn thuộc danh sách, không làm các mục sau mất dòng dẫn
        continued = (
            not is_item
            and lead_verb is not None
            and line.endswith(";")
            and i + 1 < len(lines)
            and bool(_ITEM_RE.match(lines[i + 1]))
        )
        if not is_item and not continued:
            lead_verb = None
        inherited = lead_verb if (is_item or continued) else None
        pieces = _SENTENCE_SPLIT_RE.split(line)
        shared = set() if inherited else _shared_expire(pieces)
        for k, sentence in enumerate(pieces):
            yield sentence, inherited or ("hết hiệu lực" if k in shared else None)
        if line.endswith(":"):
            verbs = _VERB_RE.findall(line)
            last = verbs[-1].lower() if verbs else None
            # Dòng dẫn "Bãi bỏ một phần ... sau đây:" không cho biết phần nào: mục con tự nói
            if last and not re.search(r"(?i)một\s+(phần|số)", line):
                lead_verb = " ".join(last.split())
            elif not is_item:
                lead_verb = None


def _kind_for_verb(verb: str) -> TextRelationKind:
    verb = " ".join(verb.lower().split())
    return {"thay thế": "replace", "bãi bỏ": "repeal"}.get(verb, "expire")


def _starts_clause(prefix: str) -> bool:
    """Số hiệu ngay sau `prefix` mở đầu một vế: đầu câu, đầu mục, sau ";" hoặc ":", hoặc sau "và"
    nối với văn bản đứng trước mà phần mô tả của văn bản đó không nhắc văn bản nào khác."""
    if _CLAUSE_START_RE.search(prefix):
        return True
    joined = _AND_END_RE.search(prefix)
    if not joined:
        return False
    previous = mentions(prefix)
    if not previous:
        return False
    description = prefix[previous[-1][1] : joined.start()]
    return not re.search(_TYPES, description) and _starts_clause(prefix[: previous[-1][0]])


def mentions(sentence: str) -> list[tuple[int, int, str]]:
    """Các số hiệu văn bản trong câu: (vị trí đầu, vị trí cuối, số hiệu), không chồng lấn."""
    found = [(m.start(), m.end(), m.group("num")) for m in _MENTION_RE.finditer(sentence)]
    for m in _NAMED_LAW_RE.finditer(sentence):
        if re.search(_TYPES, m.group("name")):
            continue  # "Luật ... Nghị định số X": số hiệu thuộc văn bản khác
        if not any(a < m.end() and m.start() < b for a, b, _ in found):
            found.append((m.start(), m.end(), m.group("num")))
    return sorted(found)


def _whole_object(gap: str) -> bool:
    """Phần giữa động từ và số hiệu cho thấy số hiệu là đối tượng trực tiếp: trống, hoặc là vế
    tiếp theo ("thay thế Nghị định số A ... và Nghị định số B") mà vế đầu cũng là văn bản."""
    if _WHOLE_GAP_RE.match(gap):
        return True
    first = mentions(gap)
    return bool(first) and bool(_WHOLE_GAP_RE.match(gap[: first[0][0]])) and _starts_clause(gap)


def _partial_head(head: str) -> bool:
    """Phần đứng trước số hiệu chỉ là phần của văn bản đó ("điểm b khoản 5 Điều 1 của", "cụm từ
    “...” tại khoản 1 Điều 2", "Phụ lục XII ban hành kèm theo", "một số điều của"), hoặc là một phần có
    tên riêng ("Bảng 3 tỷ lệ tổn thương ... tại"), hoặc là một phần của văn bản đính kèm ("các yếu tố
    A, B ... trong Tiêu chuẩn ... ban hành kèm theo"). Có số hiệu văn bản khác thì không nhận: số hiệu
    đang xét khi đó nằm trong phần mô tả của văn bản kia."""
    head = _QUOTED_RE.sub(" ", head)
    if mentions(head):
        return False
    if _PART_RE.search(head) and not _PART_FILLER_RE.sub("", _PART_RE.sub(" ", head)).strip():
        return True
    if _PART_NAMED_RE.match(head) and _PART_LINK_END_RE.search(head):
        return True
    return bool(_PART_OF_ATTACHED_RE.search(head))


def _excepted(after: str) -> bool:
    """Phần sau số hiệu có "trừ ...": văn bản không chết trọn."""
    return bool(re.search(r"(?i)(?:,|\s)trừ\b", after))


def _classify(sentence: str, start: int, end: int, inherited: str | None):
    """Loại quan hệ cho số hiệu ở [start, end) trong câu; None nếu không nhận."""
    before = sentence[:start]
    after = sentence[end:]
    verbs_before = list(_VERB_RE.finditer(before))
    # 1. Động từ đứng trước: "thay thế Nghị định số X", "Bãi bỏ Điều 17 của Thông tư số X"
    if verbs_before:
        verb = verbs_before[-1]
        kind = _kind_for_verb(verb.group(1))
        gap = before[verb.end() :]
        if kind != "expire":
            if _whole_object(gap):
                return ("whole_except", ()) if _excepted(after) else (kind, ())
            if kind == "repeal":
                provisions = parse_provisions(gap)
                if provisions:
                    return "repeal_provisions", provisions
            return ("partial", ()) if _partial_head(gap) else None
    # 2. Số hiệu là chủ thể, động từ "hết hiệu lực" đứng sau: "Nghị định số X ... hết hiệu lực"
    expire = re.search(r"(?i)hết\s+hiệu\s+lực", after)
    if expire and _UNTIL_RE.search(after[: expire.start()]):
        return None
    if expire and not _VERB_RE.search(after[: expire.start()]):
        prefix_ok = _starts_clause(before)
        provisions = None
        if not prefix_ok:
            head = re.split(r"(?:^|[;:]|\.\s)", before)[-1]
            provisions = parse_provisions(head)
            if provisions is None:
                return ("partial", ()) if _partial_head(head) else None
        if provisions:
            return "repeal_provisions", provisions
        if _excepted(after[expire.end() :]):
            return "whole_except", ()
        return "expire", ()
    # 3. Mục liệt kê dưới dòng dẫn "Bãi bỏ toàn bộ ... sau đây:"
    if inherited:
        # số hiệu mở đầu mục: cả văn bản
        if _starts_clause(before):
            return ("whole_except", ()) if _excepted(after) else (_kind_for_verb(inherited), ())
        # mục mở đầu bằng phần của văn bản: "c) Khoản 2 Điều 3; ... của Nghị định số X"
        head = _ITEM_RE.sub("", before, count=1)
        provisions = parse_provisions(head)
        if provisions and _kind_for_verb(inherited) != "replace":
            return "repeal_provisions", provisions
        if provisions or _partial_head(head):
            return "partial", ()
    return None


def stated_year(after: str) -> int | None:
    """Năm của ngày ghi ngay sau số hiệu ("số X ngày 03 tháng 7 năm 2020 ..."), None nếu không có."""
    m = _STATED_DATE_RE.match(after)
    return int(m.group(1)) if m else None


def same_document(num: str, year: int | None, issued: date | None) -> bool:
    """Số hiệu trong câu có đúng là văn bản trong kho không, xét năm ghi sau số hiệu.

    Thiếu một trong hai năm thì tin như trước. Số hiệu tự chứa năm của câu thì tin số hiệu.
    """
    if year is None or issued is None or issued.year == year:
        return True
    return re.search(rf"(?<!\d){year}(?!\d)", num) is not None


def extract_text_relations(
    doc_id: str,
    articles: Iterable[tuple[str | None, str]],
    resolve: Callable[[str], str | None],
    *,
    issue_dates: Mapping[str, date | None] | None = None,
) -> list[TextRelation]:
    """Quan hệ hiệu lực mà văn bản `doc_id` nói về văn bản khác.

    `articles` là (số Điều, nguyên văn); `resolve` đổi số hiệu trong câu thành doc_id trong kho
    (None nếu không có hoặc khớp nhiều văn bản). Văn bản nói về chính nó thì bỏ qua.
    `issue_dates` (doc_id -> ngày ban hành) để bỏ số hiệu trùng của văn bản khác, xem `same_document`.
    """
    dates = issue_dates or {}
    found: dict[tuple[str, str, tuple], TextRelation] = {}
    for article_number, text in articles:
        for sentence, inherited in _sentences(text):
            if not _VERB_RE.search(sentence) and not inherited:
                continue
            for start, end, num in mentions(sentence):
                target = resolve(num)
                if not target or target == doc_id:
                    continue
                if not same_document(num, stated_year(sentence[end:]), dates.get(target)):
                    continue
                classified = _classify(sentence, start, end, inherited)
                if classified is None:
                    continue
                kind, provisions = classified
                key = (target, kind, provisions)
                if key not in found:
                    found[key] = TextRelation(
                        source_doc_id=doc_id,
                        target_doc_id=target,
                        kind=kind,
                        target_num=num,
                        provisions=provisions,
                        source_article=article_number,
                        evidence=sentence.strip()[:MAX_EVIDENCE_CHARS],
                    )
    return list(found.values())


def incoming_text(
    relations: Iterable[TextRelation], doc_id: str, *, whole: bool | None = None
) -> list[TextRelation]:
    """Quan hệ câu chữ trỏ vào `doc_id`; `whole=True` chỉ lấy loại cả văn bản."""
    return [
        r for r in relations if r.target_doc_id == doc_id and (whole is None or r.whole == whole)
    ]
