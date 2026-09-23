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
3. `listed`              giữ: có trong data/testset/document_list.csv, bất kể vai trò. Danh sách này
                         do người chọn nên đáng tin hơn đồ thị quan hệ của vbpl.
4. `labor_title`         giữ: tiêu đề có từ khóa của lĩnh vực (`LABOR_TITLE_RE`), ở bất kỳ bậc nào.
5. `too_deep`            loại: depth trong discovered.jsonl lớn hơn `max_depth`.
4. `law_as_guidance`     Luật/Bộ luật mà nguồn ghi là "hướng dẫn thi hành" (mã 9) một luật khác.
                         Luật không hướng dẫn luật; đây là nhiễu của nguồn, ví dụ Bộ luật Tố tụng
                         dân sự bị ghi là văn bản hướng dẫn Bộ luật Lao động.
5. `parent_not_guidance` chỉ đi tiếp từ luật gốc và từ văn bản hướng dẫn (mã 9). Văn bản vào bằng
                         mã 1/10/12 (luật sửa đổi, bãi bỏ, bị thay thế) được giữ, nhưng những gì
                         đi ra từ nó thì không: luật sửa nhiều luật như Luật Thanh tra 2025 hay
                         Luật Doanh nghiệp 2020 dẫn sang Luật Nhà ở, Luật Đất đai, Luật Đê điều.
Thêm một luật kế thừa: văn bản đi vào từ một văn bản đã bị loại thì cũng bị loại (`parent_out`),
trừ khi chính nó được giữ bởi luật 3 hoặc 4.

Trường `rule` của `ScopeDecision` ghi luật đã quyết, cả khi giữ, để soát lại được danh sách.

Văn bản cũ đã bị bãi bỏ hoặc thay thế (mã 1, 12) vẫn được giữ, vì filter_validity và tool
get_document_status cần chúng để trả lời "quy định cũ là gì, bị thay bởi văn bản nào".

Văn bản có trong data/raw mà không có trong discovered.jsonl (nạp tay) thì giữ, vì không biết
đường đi của nó.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lawrag.storage.raw import RawStore

JsonDict = dict[str, Any]

GUIDANCE_CODE = 9
LAW_TYPES = frozenset({"Luật", "Bộ luật"})
DEFAULT_MAX_DEPTH = 2

# "HĐND Tỉnh Hà Tĩnh", "UBND Thành phố Hà Nội", "CT UBND Tỉnh Đồng Tháp", "Hội đồng nhân dân tỉnh".
# Không khớp "Uỷ ban Thường vụ Quốc hội" hay "Viện kiểm sát nhân dân tối cao" (cơ quan trung ương).
LOCAL_AGENCY_RE = re.compile(
    r"\b(HĐND|UBND|Hội đồng nhân dân|(Ủy|Uỷ) ban nhân dân)\b", re.IGNORECASE
)
LOCAL_DOC_NUM_RE = re.compile(r"-(HĐND|UBND)\b")
# Từ khóa lĩnh vực trong tiêu đề. Cố ý không có "giáo dục nghề nghiệp", "dạy nghề": nhóm này nằm
# ở ranh giới, người dùng quyết định qua document_list.csv hoặc excluded_ids.txt.
LABOR_TITLE_RE = re.compile(
    r"lao động|tiền lương|mức lương|lương hưu|lương tối thiểu|bảo hiểm xã hội|bảo hiểm thất nghiệp"
    r"|việc làm|công đoàn|an toàn, vệ sinh lao động|tai nạn lao động|bệnh nghề nghiệp|hưu trí"
    r"|đình công|thanh tra lao động",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScopeDecision:
    doc_id: str
    keep: bool
    # Luật đã quyết: lý do loại khi keep=False, luật giữ lại (listed, labor_title, path) khi keep=True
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
    agency = str(doc.get("agencyName") or "")
    doc_num = str(doc.get("docNum") or "")
    return bool(LOCAL_AGENCY_RE.search(agency) or LOCAL_DOC_NUM_RE.search(doc_num))


def is_law(doc: Mapping[str, Any]) -> bool:
    """Luật hoặc Bộ luật do Quốc hội ban hành, xét theo loại văn bản rồi theo số hiệu."""
    doc_type = doc.get("docType")
    name = doc_type.get("name") if isinstance(doc_type, Mapping) else doc_type
    return name in LAW_TYPES or "/QH" in str(doc.get("docNum") or "")


def has_labor_title(doc: Mapping[str, Any]) -> bool:
    """Tiêu đề có từ khóa của lĩnh vực lao động."""
    return bool(LABOR_TITLE_RE.search(str(doc.get("title") or "")))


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
) -> dict[str, ScopeDecision]:
    """Quyết định giữ hay loại cho từng văn bản trong `docs` (id → payload /doc).

    `discovered` là các dòng của discovered.jsonl (id, depth, via_code, from_id).
    """
    excluded_ids = excluded_ids or set()
    listed_ids = listed_ids or set()
    routes = {str(r["id"]): r for r in discovered}
    decisions: dict[str, ScopeDecision] = {}

    def keep_rule(doc_id: str) -> str | None:
        """Luật giữ lại thắng mọi luật đường đi; None là chưa quyết."""
        if doc_id in listed_ids:
            return "listed"
        if has_labor_title(docs.get(doc_id) or {}):
            return "labor_title"
        return None

    def own_reason(doc_id: str) -> str | None:
        route = routes.get(doc_id)
        if doc_id in excluded_ids:
            return "excluded_manual"
        if is_local(docs.get(doc_id) or {}):
            return "local"
        if keep_rule(doc_id) or route is None:
            return None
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
    )
    return {path.stem: decisions[path.stem] for path in paths if path.stem in decisions}
