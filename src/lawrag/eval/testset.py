"""Bộ kiểm thử: schema một câu hỏi, chuyển bảng của người viết sang `questions.jsonl`, kiểm nhãn.

Người viết câu hỏi điền bảng theo `docs/huong-dan-viet-cau-hoi.md` (cột tiếng Việt, nhãn ghi kiểu
`45/2019/QH14 Điều 98 Khoản 3; 145/2020/NĐ-CP Điều 57`). Lệnh này đọc bảng đó, chuẩn hóa thành
`Question`, kiểm từng nhãn có trong kho (`chunks.jsonl`) rồi ghi `data/testset/questions.jsonl`, là
file mà mọi script đo đọc vào.

Nhãn ghi theo số hiệu và số Điều chứ không theo `chunk_id`, vì `chunk_id` đổi khi chunker đổi cách
tách. `CorpusIndex` nối nhãn với chunk: một chunk khớp nhãn khi cùng văn bản, cùng Điều (văn bản cũ
chia mục La Mã thì số mục nằm ở chỗ số Điều), và nếu nhãn ghi Khoản thì chunk là đúng Khoản đó hoặc
là cả Điều chứa nó.

Năm nhóm và nhãn route kỳ vọng (đề cương mục 3.5):

    1  tra cứu trực tiếp                        retrieve
    2  nhiều bước: luật -> văn bản hướng dẫn    retrieve, >= 2 nhãn
    3  hiệu lực, thời điểm                      retrieve, có as_of, truy xuất không lọc hiệu lực
    4  ngoài phạm vi                            refuse, không nhãn
       không có căn cứ trong kho                retrieve, has_basis = false, không nhãn
    5  tính toán                                retrieve, có numeric_answer

Bộ câu hỏi lại (HITL) nằm ở file riêng (`questions_hitl.csv` -> `questions_hitl.jsonl`, `make
testset-hitl`): id `h<nhóm>-NN`, route kỳ vọng "hỏi lại", cột `chi_tiet_thieu` (từ khóa của chi tiết
người hỏi chưa nêu, phân cách bằng `;`) và `tra_loi_bo_sung` (câu người hỏi trả lời khi được hỏi lại);
nhãn, đáp án mẫu, giá trị số là của câu trả lời **sau khi** đã bổ sung chi tiết. Tách khỏi bộ chính để
không đổi mẫu số của các bảng đo với HITL tắt.

Cách chạy:
    make testset
    python -m lawrag.eval.testset --csv data/testset/questions_draft1.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lawrag.config import get_settings
from lawrag.schemas import Chunk

Route = Literal["retrieve", "clarify", "refuse"]
Split = Literal["dev", "test"]

GROUP_NAMES = {
    1: "tra cứu trực tiếp",
    2: "nhiều bước",
    3: "hiệu lực",
    4: "ngoài phạm vi / không căn cứ",
    5: "tính toán",
}
DEV_SHARE = 4  # 1 trên 4 câu vào dev, khoảng 25% (đề cương mục 3.5)
# Câu biến thể viết tắt (deviation #37) có id là id câu gốc thêm "v" (`q1-16v`), cột `bien_the_cua`
# ghi id câu gốc, và dùng chung split với câu gốc. Mọi lệnh đo mặc định bỏ qua biến thể.
VARIANT_SUFFIX = "v"
# Trường phải giống hệt câu gốc; `make testset` kiểm từng cặp.
VARIANT_SAME_AS_BASE = (
    "group",
    "split",
    "gold",
    "numeric_answer",
    "as_of",
    "expected_route",
    "has_basis",
)
ROUTES = {"truy xuất": "retrieve", "từ chối": "refuse", "hỏi lại": "clarify"}
BASIS = {"có": True, "không": False}


class GoldRef(BaseModel):
    """Một điều khoản đúng: số hiệu văn bản + Điều (hoặc số mục La Mã) + Khoản nếu cần."""

    model_config = ConfigDict(extra="forbid")

    doc_num: str
    article: str
    clause: str | None = None

    def label(self) -> str:
        return f"{self.doc_num} Điều {self.article}" + (
            f" Khoản {self.clause}" if self.clause else ""
        )


class NumericAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: float
    unit: str


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^(q[1-5]-\d+v?|h[1-5]-\d+)$")
    group: int = Field(ge=1, le=5)
    question: str = Field(min_length=10)
    gold: list[GoldRef] = Field(default_factory=list)
    reference_answer: str | None = None
    numeric_answer: NumericAnswer | None = None
    expected_route: Route = "retrieve"
    has_basis: bool = True
    as_of: date | None = None
    split: Split
    snapshot_date: date
    drafted_by: str
    reviewed_by: list[str] = Field(default_factory=list)
    notes: str | None = None
    variant_of: str | None = Field(default=None, pattern=r"^q[1-5]-\d+$")
    # Câu hỏi lại (HITL): từ khóa của chi tiết còn thiếu và câu người hỏi trả lời khi được hỏi lại
    missing_detail: list[str] = Field(default_factory=list)
    clarify_reply: str | None = None

    @model_validator(mode="after")
    def _group_rules(self) -> Question:
        if not self.id.startswith((f"q{self.group}-", f"h{self.group}-")):
            raise ValueError(f"id {self.id} không khớp nhóm {self.group}")
        if self.id.startswith("h") and self.expected_route != "clarify":
            raise ValueError(
                'câu id "h<nhóm>-NN" thuộc bộ câu hỏi lại, route kỳ vọng phải là "hỏi lại"'
            )
        if self.expected_route == "clarify":
            if not self.missing_detail or not (self.clarify_reply or "").strip():
                raise ValueError("câu hỏi lại cần chi_tiet_thieu và tra_loi_bo_sung")
            if not self.gold:
                raise ValueError("câu hỏi lại cần điều khoản đúng cho câu trả lời sau khi bổ sung")
        if self.id.endswith(VARIANT_SUFFIX) != (self.variant_of is not None):
            raise ValueError(f'id {self.id}: đuôi "v" và cột bien_the_cua phải đi cùng nhau')
        if self.variant_of is not None and self.id != f"{self.variant_of}{VARIANT_SUFFIX}":
            raise ValueError(f"id biến thể của {self.variant_of} phải là {self.variant_of}v")
        if self.expected_route == "refuse" and (self.group != 4 or self.gold):
            raise ValueError("chỉ câu nhóm 4 ngoài phạm vi có route từ chối, và không có nhãn")
        if not self.has_basis and (self.group != 4 or self.gold):
            raise ValueError("chỉ câu nhóm 4 mới không có căn cứ, và không có nhãn")
        if self.expected_route == "retrieve" and self.has_basis and not self.gold:
            raise ValueError("câu cần truy xuất và có căn cứ thì phải có điều khoản đúng")
        if self.group == 2 and len(self.gold) < 2:
            raise ValueError("câu nhóm 2 cần ít nhất hai điều khoản")
        if self.group == 5 and self.numeric_answer is None:
            raise ValueError("câu nhóm 5 cần gia_tri_so và don_vi")
        return self

    @property
    def is_retrieval_case(self) -> bool:
        """Câu dùng để đo truy xuất: cần truy xuất và có điều khoản đúng."""
        return self.expected_route == "retrieve" and self.has_basis and bool(self.gold)

    @property
    def is_variant(self) -> bool:
        """Câu biến thể viết tắt, chép nhãn từ câu gốc: chỉ dùng để đo bước mở rộng viết tắt."""
        return self.variant_of is not None


def assign_split(question_id: str) -> Split:
    """Chia dev/test tất định theo id, thêm câu mới không làm xáo câu cũ."""
    return "dev" if hashlib.sha1(question_id.encode()).digest()[0] % DEV_SHARE == 0 else "test"


_REF_RE = re.compile(
    r"^\s*(?P<doc>\S.*?)\s+(?:Điều|Mục)\s+(?P<article>[0-9A-Za-z]+)"
    r"(?:\s*,?\s*Khoản\s+(?P<clause>[0-9A-Za-z]+))?\s*$"
)


def parse_refs(text: str) -> list[GoldRef]:
    """`45/2019/QH14 Điều 98 Khoản 3; 21-LB/TT Mục II` -> danh sách GoldRef."""
    refs = []
    for part in filter(None, (p.strip() for p in (text or "").split(";"))):
        match = _REF_RE.match(part)
        if not match:
            raise ValueError(f"không đọc được điều khoản {part!r}")
        refs.append(
            GoldRef(doc_num=match["doc"].strip(), article=match["article"], clause=match["clause"])
        )
    return refs


def _number(text: str) -> float:
    return float(text.replace(" ", "").replace(".", "").replace(",", "."))


def from_csv_row(row: dict[str, str], snapshot_date: date) -> Question:
    """Một dòng bảng của người viết -> Question. Lỗi thì ném ValueError có id câu."""
    qid = (row.get("id") or "").strip().lower()
    variant_of = (row.get("bien_the_cua") or "").strip().lower() or None
    try:
        value = (row.get("gia_tri_so") or "").strip()
        reviewer = (row.get("nguoi_duyet") or "").strip()
        return Question(
            id=qid,
            group=int(row["nhom"]),
            question=row["cau_hoi"].strip(),
            gold=parse_refs(row.get("dieu_khoan_dung") or ""),
            reference_answer=(row.get("dap_an_mau") or "").strip() or None,
            numeric_answer=(
                NumericAnswer(value=_number(value), unit=(row.get("don_vi") or "").strip())
                if value
                else None
            ),
            expected_route=ROUTES[(row.get("route_ky_vong") or "truy xuất").strip().lower()],
            has_basis=BASIS[(row.get("co_can_cu") or "có").strip().lower()],
            as_of=(row.get("thoi_diem") or "").strip() or None,
            # Biến thể dùng chung split với câu gốc, không băm id riêng
            split=assign_split(variant_of or qid),
            snapshot_date=snapshot_date,
            drafted_by=(row.get("nguoi_viet") or "").strip(),
            reviewed_by=[reviewer] if reviewer else [],
            notes=(row.get("ghi_chu") or "").strip() or None,
            variant_of=variant_of,
            missing_detail=[
                x.strip() for x in (row.get("chi_tiet_thieu") or "").split(";") if x.strip()
            ],
            clarify_reply=(row.get("tra_loi_bo_sung") or "").strip() or None,
        )
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{qid or '?'}: {exc}") from exc


def force_split(questions: list[Question], split: Split) -> list[Question]:
    """Gán cùng một split cho mọi câu (batch chỉ dùng để đo, chưa ai thấy: test)."""
    return [q.model_copy(update={"split": split}) for q in questions]


def read_csv(path: Path, snapshot_date: date) -> list[Question]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return [from_csv_row(row, snapshot_date) for row in csv.DictReader(fh)]


def read_questions(path: Path, *, include_variants: bool = False) -> list[Question]:
    """Đọc `questions.jsonl`. Mặc định bỏ câu biến thể viết tắt để mọi lệnh đo (eval-retrieval,
    eval-tune, baseline-dev, agent-dev, eval-citations) không tính trùng nhãn với câu gốc."""
    with path.open(encoding="utf-8") as fh:
        questions = [Question.model_validate_json(line) for line in fh if line.strip()]
    return questions if include_variants else [q for q in questions if not q.is_variant]


def write_questions(path: Path, questions: Iterable[Question]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [q.model_dump_json(exclude_none=True) for q in questions]
    path.write_text("".join(r + "\n" for r in rows), encoding="utf-8")
    return len(rows)


# ---- nối nhãn với kho ---------------------------------------------------------------------------


def norm_doc_num(doc_num: str | None) -> str:
    """`86 /2025/TT-BCA` và `86/2025/tt-bca` là một số hiệu."""
    return re.sub(r"\s+", "", doc_num or "").upper()


@dataclass
class CorpusIndex:
    doc_ids_by_num: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    chunks_by_article: dict[tuple[str, str], list[Chunk]] = field(
        default_factory=lambda: defaultdict(list)
    )

    @classmethod
    def from_chunks(cls, chunks: Iterable[Chunk]) -> CorpusIndex:
        index = cls()
        for chunk in chunks:
            index.doc_ids_by_num[norm_doc_num(chunk.metadata.doc_num)].add(chunk.doc_id)
            if chunk.metadata.article_number:
                index.chunks_by_article[(chunk.doc_id, chunk.metadata.article_number)].append(chunk)
        return index

    def resolve(self, ref: GoldRef) -> tuple[str | None, str | None]:
        """(doc_id, lỗi); có lỗi thì doc_id là None."""
        doc_ids = self.doc_ids_by_num.get(norm_doc_num(ref.doc_num), set())
        if not doc_ids:
            return None, f"{ref.label()}: không có văn bản số hiệu này trong kho"
        if len(doc_ids) > 1:
            return None, f"{ref.label()}: số hiệu ứng với nhiều văn bản {sorted(doc_ids)}"
        doc_id = next(iter(doc_ids))
        chunks = self.chunks_by_article.get((doc_id, ref.article))
        if not chunks:
            return None, f"{ref.label()}: văn bản không có Điều/mục {ref.article}"
        if ref.clause and not any(clause_in_chunk(c, ref.clause) for c in chunks):
            return None, f"{ref.label()}: không thấy Khoản {ref.clause}"
        return doc_id, None


def clause_in_chunk(chunk: Chunk, clause: str) -> bool:
    """Chunk là đúng Khoản đó, hoặc là chunk cả Điều có dòng bắt đầu bằng `<clause>.`."""
    if chunk.metadata.clause_number is not None:
        return chunk.metadata.clause_number == clause
    return re.search(rf"(^|\n)\s*{re.escape(clause)}\s*[.)]", chunk.text) is not None


def chunk_matches(chunk: Chunk, ref: GoldRef, doc_id: str) -> bool:
    """Chunk truy xuất được có trúng nhãn không.

    Nhãn ghi Khoản thì chunk phải là đúng Khoản đó, hoặc là chunk không gắn số Khoản mà thật sự chứa
    Khoản đó (chunk cả Điều). Chunk đoạn dẫn `:dau` và mảnh cắt an toàn `~i` cũng không gắn số Khoản
    nhưng không chứa Khoản được hỏi, nên không được tính là trúng.
    """
    meta = chunk.metadata
    if chunk.doc_id != doc_id or meta.article_number != ref.article:
        return False
    return ref.clause is None or clause_in_chunk(chunk, ref.clause)


def load_index(chunks_path: Path) -> CorpusIndex:
    with chunks_path.open(encoding="utf-8") as fh:
        return CorpusIndex.from_chunks(
            Chunk.model_validate_json(line) for line in fh if line.strip()
        )


def check_variants(questions: list[Question]) -> list[str]:
    """Biến thể phải có câu gốc (không phải biến thể) và giống hệt câu gốc ở các trường nhãn."""
    by_id = {q.id: q for q in questions}
    errors = []
    for q in questions:
        if q.variant_of is None:
            continue
        base = by_id.get(q.variant_of)
        if base is None:
            errors.append(f"{q.id}: câu gốc {q.variant_of} không có trong bảng")
        elif base.is_variant:
            errors.append(f"{q.id}: câu gốc {base.id} cũng là biến thể")
        else:
            errors += [
                f"{q.id}: {name} khác câu gốc {base.id}"
                for name in VARIANT_SAME_AS_BASE
                if getattr(q, name) != getattr(base, name)
            ]
    return errors


def check(questions: list[Question], index: CorpusIndex) -> list[str]:
    errors = [f"{qid}: id trùng" for qid, n in Counter(q.id for q in questions).items() if n > 1]
    errors += check_variants(questions)
    for q in questions:
        for ref in q.gold:
            _, error = index.resolve(ref)
            if error:
                errors.append(f"{q.id}: {error}")
    return errors


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--csv", type=Path, default=Path("data/testset/questions_draft1.csv"))
    parser.add_argument("--out", type=Path, default=Path("data/testset/questions.jsonl"))
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument(
        "--split",
        choices=["dev", "test"],
        help="gán cùng một split cho mọi câu thay vì chia theo id (batch 4: test)",
    )
    args = parser.parse_args(argv)

    try:
        questions = read_csv(args.csv, date.fromisoformat(settings.snapshot_date))
    except ValueError as exc:
        raise SystemExit(f"{args.csv}: {exc}") from exc
    if args.split:
        questions = force_split(questions, args.split)
    errors = check(questions, load_index(args.chunks))

    independent = [q for q in questions if not q.is_variant]
    variants = [q for q in questions if q.is_variant]
    by_group = Counter(q.group for q in independent)
    print(f"{len(independent)} câu độc lập + {len(variants)} biến thể viết tắt từ {args.csv}")
    for g in sorted(by_group):
        dev = sum(q.split == "dev" for q in independent if q.group == g)
        print(f"  nhóm {g} ({GROUP_NAMES[g]}): {by_group[g]} câu, dev {dev}")
    print(f"  dùng để đo truy xuất: {sum(q.is_retrieval_case for q in independent)} câu")
    print(
        f"  biến thể: {len(variants)} câu, dev {sum(q.split == 'dev' for q in variants)}, "
        f"đo truy xuất {sum(q.is_retrieval_case for q in variants)} (tách riêng, không tính ở trên)"
    )
    print(f"  chưa có người duyệt: {sum(not q.reviewed_by for q in questions)} câu")
    if errors:
        print("\n".join(f"  lỗi: {e}" for e in errors))
        return 1
    print(f"wrote {write_questions(args.out, questions)} dòng (gồm biến thể) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
