"""Luật lọc phạm vi kho: văn bản nào trong data/raw được đưa vào chunk và bảng tri thức.

Vì sao cần: `discover` đi theo quan hệ văn bản tới 3 bậc, và bậc càng xa thì càng trôi khỏi lĩnh
vực lao động (deviation #14). Ví dụ Nghị định 200/2026 về trái phiếu lọt vào qua chuỗi ba lần
"được sửa đổi" liên tiếp từ Bộ luật Lao động; 32 nghị quyết, quyết định của HĐND/UBND tỉnh lọt
vào qua mã 9 vì vbpl coi chúng là văn bản hướng dẫn luật. Trường lĩnh vực của gateway để
"Chưa phân loại" ở phần lớn văn bản nên không lọc theo lĩnh vực được, phải lọc theo đường đi.

Lọc lúc đọc, không xóa raw (CLAUDE.md): đổi luật thì chạy lại `make process`, không crawl lại.

Độ sâu trong discovered.jsonl là **thứ tự BFS tình cờ tìm thấy**, không phải mức liên quan: danh
sách "văn bản hướng dẫn" của Bộ luật Lao động trên vbpl chỉ có 9 văn bản, thiếu cả Nghị định
145/2020, nên nghị định này được tìm thấy qua đường vòng 3 bậc. Vì vậy hai luật giữ lại đứng trước
các luật loại theo đường đi.

Các luật, xét theo thứ tự, luật đầu tiên khớp là quyết định:
1. `excluded_manual`     loại: id nằm trong data/testset/excluded_ids.txt (người duyệt tay).
2. `local`               loại: cơ quan ban hành là HĐND hoặc UBND, đề cương chỉ lấy văn bản trung ương.
   `not_normative`       loại: nguồn không phân loại là văn bản quy phạm pháp luật (công văn,
                         "văn bản khác", sắc lệnh cũ chưa phân loại, văn bản hợp nhất); đề cương
                         mục 2.3 chỉ lấy văn bản quy phạm pháp luật. Xét sau `listed`: văn bản
                         người duyệt đã thêm vào document_list.csv thì vẫn giữ.
3. `listed`              giữ: có trong data/testset/document_list.csv, bất kể vai trò. Danh sách này
                         do người chọn nên đáng tin hơn đồ thị quan hệ của vbpl.
4. `labor_title`         giữ: tiêu đề có từ khóa của lĩnh vực (`lawrag.domain.LABOR_TITLE_RE`, dùng chung với discover), ở bất kỳ bậc nào.
   `relation`            giữ: discover ghi `relevance` là `guidance` (hướng dẫn một văn bản lõi),
                         hoặc `basis` (lấy một luật lao động làm căn cứ) mà do Bộ Lao động -
                         Thương binh và Xã hội ban hành, ở bất kỳ bậc nào. Bắt các văn bản lõi có
                         tiêu đề không chứa từ khóa, ví dụ TT 11/2013/TT-BLĐTBXH "Danh mục công
                         việc nhẹ được sử dụng người dưới 15 tuổi làm việc".
   `basis_review`        loại, chờ người duyệt: `basis` do cơ quan khác ban hành. Nhóm này trộn văn
                         bản lõi (TT 46/2016/TT-BYT danh mục bệnh cần chữa trị dài ngày, NĐ 43/2021
                         CSDL bảo hiểm) với nghị định chỉ liệt kê Bộ luật Lao động trong phần căn
                         cứ (thi hành án hình sự, tinh giản biên chế). Giữ văn bản nào thì thêm id
                         vào data/testset/document_list.csv.
5. `too_deep`            loại: depth trong discovered.jsonl lớn hơn `max_depth`.
4. `law_as_guidance`     Luật/Bộ luật mà nguồn ghi là "hướng dẫn thi hành" (mã 9) một luật khác.
                         Luật không hướng dẫn luật; đây là nhiễu của nguồn, ví dụ Bộ luật Tố tụng
                         dân sự bị ghi là văn bản hướng dẫn Bộ luật Lao động.
5. `parent_not_guidance` chỉ đi tiếp từ luật gốc và từ văn bản hướng dẫn (mã 9). Văn bản vào bằng
                         mã 1/10/12 (luật sửa đổi, bãi bỏ, bị thay thế) được giữ, nhưng những gì
                         đi ra từ nó thì không: luật sửa nhiều luật như Luật Thanh tra 2025 hay
                         Luật Doanh nghiệp 2020 dẫn sang Luật Nhà ở, Luật Đất đai, Luật Đê điều.
Thêm một luật kế thừa: văn bản đi vào từ một văn bản đã bị loại thì cũng bị loại (`parent_out`),
trừ khi chính nó được giữ bởi luật 3, 4 hoặc `relation`.

Trường `rule` của `ScopeDecision` ghi luật đã quyết, cả khi giữ, để soát lại được danh sách.

Văn bản cũ đã bị bãi bỏ hoặc thay thế (mã 1, 12) vẫn được giữ, vì filter_validity và tool
get_document_status cần chúng để trả lời "quy định cũ là gì, bị thay bởi văn bản nào".

Văn bản có trong data/raw mà không có trong discovered.jsonl bị loại (`not_discovered`) trừ khi
luật 3, 4 hoặc `relation` giữ nó. Raw không bao giờ bị xóa, nên sau khi `discover` đổi chiến lược
thì văn bản của lần gom cũ vẫn còn trên đĩa; không có luật này chúng sẽ lọt lại vào kho. Văn bản nạp tay thì
thêm vào document_list.csv. Chưa có discovered.jsonl (chưa chạy discover) thì luật này không áp.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lawrag.domain import is_labor_title, is_local_text
from lawrag.storage.raw import RawStore

JsonDict = dict[str, Any]

GUIDANCE_CODE = 9
LAW_TYPES = frozenset({"Luật", "Bộ luật"})
DEFAULT_MAX_DEPTH = 2
# Văn bản do Bộ LĐTBXH ban hành: "11/2013/TT-BLĐTBXH", "05/2006/QĐ-BLĐTBXH", "21/1999/TT-LĐTBXH"
LABOR_MINISTRY_NUM_RE = re.compile(r"LĐ-?TBXH")


@dataclass(frozen=True)
class ScopeDecision:
    doc_id: str
    keep: bool
    # Luật đã quyết: lý do loại khi keep=False, luật giữ lại (listed, labor_title, relation, path)
    # khi keep=True
    rule: str | None = None
    depth: int | None = None

    @property
    def reason(self) -> str | None:
        """Lý do loại; None khi văn bản được giữ."""
        return None if self.keep else self.rule

    def as_row(self) -> JsonDict:
        return {
            "doc_id": self.doc_id,
            "keep": self.keep,
            "rule": self.rule,
            "reason": self.reason,
            "depth": self.depth,
        }


def is_local(doc: Mapping[str, Any]) -> bool:
    """Văn bản do HĐND hoặc UBND ban hành, xét theo cơ quan rồi theo đuôi số hiệu."""
    return is_local_text(str(doc.get("agencyName") or ""), str(doc.get("docNum") or ""))


def is_law(doc: Mapping[str, Any]) -> bool:
    """Luật hoặc Bộ luật do Quốc hội ban hành, xét theo loại văn bản rồi theo số hiệu."""
    doc_type = doc.get("docType")
    name = doc_type.get("name") if isinstance(doc_type, Mapping) else doc_type
    return name in LAW_TYPES or "/QH" in str(doc.get("docNum") or "")


NORMATIVE_GROUP = "VBQPPL"


def is_normative(doc: Mapping[str, Any]) -> bool | None:
    """Văn bản quy phạm pháp luật theo phân loại của nguồn; None khi payload không có phân loại."""
    doc_type = doc.get("docType")
    classified = isinstance(doc_type, Mapping) and "parentCode" in doc_type
    if doc.get("docGroup") is None and not classified:
        return None
    # Payload thật luôn có khóa parentCode; văn bản chưa phân loại (công văn, sắc lệnh cũ) để None
    group = doc.get("docGroup") or (doc_type.get("parentCode") if classified else None)
    return group == NORMATIVE_GROUP


def has_labor_title(doc: Mapping[str, Any]) -> bool:
    """Tiêu đề có từ khóa của lĩnh vực lao động."""
    return is_labor_title(str(doc.get("title") or ""))


def load_listed_ids(path: Path) -> set[str]:
    """Đọc id trong data/testset/document_list.csv (mọi vai trò)."""
    if not path.exists():
        return set()
    with path.open(encoding="utf-8", newline="") as fh:
        return {str(r["doc_id"]).strip() for r in csv.DictReader(fh) if r.get("doc_id")}


def load_excluded_ids(path: Path) -> set[str]:
    """Đọc danh sách loại tay: mỗi dòng một id, bỏ dòng trống và phần sau dấu #."""
    if not path.exists():
        return set()
    ids: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.split("#", 1)[0].strip()
        if value:
            ids.add(value)
    return ids


def decide_scope(
    docs: Mapping[str, Mapping[str, Any]],
    discovered: Iterable[JsonDict],
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    excluded_ids: set[str] | None = None,
    listed_ids: set[str] | None = None,
    require_route: bool = True,
) -> dict[str, ScopeDecision]:
    """Quyết định giữ hay loại cho từng văn bản trong `docs` (id → payload /doc).

    `require_route=False` khi không có discovered.jsonl: văn bản thiếu đường đi thì giữ.

    `discovered` là các dòng của discovered.jsonl (id, depth, via_code, from_id).
    """
    excluded_ids = excluded_ids or set()
    listed_ids = listed_ids or set()
    routes = {str(r["id"]): r for r in discovered}
    decisions: dict[str, ScopeDecision] = {}

    def keep_rule(doc_id: str) -> str | None:
        """Luật giữ lại thắng mọi luật đường đi; None là chưa quyết."""
        doc = docs.get(doc_id) or {}
        if doc_id in listed_ids:
            return "listed"
        if has_labor_title(doc):
            return "labor_title"
        why = (routes.get(doc_id) or {}).get("relevance")
        if why == "guidance":
            return "relation"
        if why == "basis" and LABOR_MINISTRY_NUM_RE.search(str(doc.get("docNum") or "")):
            return "relation"
        return None

    def own_reason(doc_id: str) -> str | None:
        route = routes.get(doc_id)
        if doc_id in excluded_ids:
            return "excluded_manual"
        if is_local(docs.get(doc_id) or {}):
            return "local"
        if doc_id not in listed_ids and is_normative(docs.get(doc_id) or {}) is False:
            return "not_normative"
        if keep_rule(doc_id):
            return None
        if route is not None and route.get("relevance") == "basis":
            return "basis_review"
        if route is None:
            return "not_discovered" if require_route else None
        if route.get("depth") is not None and int(route["depth"]) > max_depth:
            return "too_deep"
        if route.get("via_code") == GUIDANCE_CODE and is_law(docs.get(doc_id) or {}):
            return "law_as_guidance"
        parent = routes.get(str(route.get("from_id") or ""))
        if parent is not None and parent.get("depth") and parent.get("via_code") != GUIDANCE_CODE:
            return "parent_not_guidance"
        return None

    def decide(doc_id: str, seen: frozenset[str] = frozenset()) -> ScopeDecision:
        if doc_id in decisions:
            return decisions[doc_id]
        route = routes.get(doc_id) or {}
        depth = route.get("depth")
        reason = own_reason(doc_id)
        kept_by = None if reason else keep_rule(doc_id)
        parent_id = str(route.get("from_id") or "")
        # Chỉ xét cha có trong kho; cha không có raw thì không có cơ sở để loại con
        if reason is None and kept_by is None and parent_id and parent_id in docs:
            if parent_id not in seen and not decide(parent_id, seen | {doc_id}).keep:
                reason = "parent_out"
        rule = reason or kept_by or "path"
        decision = ScopeDecision(doc_id=doc_id, keep=reason is None, rule=rule, depth=depth)
        decisions[doc_id] = decision
        return decision

    for doc_id in docs:
        decide(doc_id)
    return {doc_id: decisions[doc_id] for doc_id in docs}


def scope_for_store(
    store: RawStore,
    paths: Iterable[Path],
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    excluded_path: Path | None = None,
    listed_path: Path | None = None,
) -> dict[str, ScopeDecision]:
    """Quyết định phạm vi cho các file raw trong `paths`, đọc discovered.jsonl của cùng kho.

    Luật kế thừa cần payload của cả văn bản cha, nên đọc mọi file trong data/raw/docs chứ không
    chỉ `paths`; kết quả trả về chỉ gồm các id của `paths`.
    """
    docs = {path.stem: store.read_json(path) or {} for path in sorted(store.docs.glob("*.json"))}
    excluded = load_excluded_ids(excluded_path) if excluded_path else set()
    listed = load_listed_ids(listed_path) if listed_path else set()
    decisions = decide_scope(
        docs,
        store.read_jsonl(store.discovered),
        max_depth=max_depth,
        excluded_ids=excluded,
        listed_ids=listed,
        require_route=store.discovered.exists(),
    )
    return {path.stem: decisions[path.stem] for path in paths if path.stem in decisions}
