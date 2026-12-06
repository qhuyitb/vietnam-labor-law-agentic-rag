"""Đối chiếu độ phủ độc lập: lật toàn bộ danh mục vbpl, so với danh sách discover đã gom.

Vì sao cần: `discover.py` chỉ đi theo quan hệ mà vbpl ghi lại. Văn bản lao động không có cạnh nào
nối với kho thì discover không bao giờ thấy, và dòng `not discovered: 0` của discover cũng không
bắt được, vì nó chỉ xét hàng xóm của văn bản đã có. Lệnh này kiểm từ phía ngược lại: lấy **mọi**
văn bản của nguồn, lọc bằng đúng định nghĩa lĩnh vực mà discover dùng (`lawrag.domain`), rồi xem
văn bản nào đủ điều kiện mà kho chưa có.

Không dùng tìm kiếm theo từ khóa của gateway: `POST /doc/all` với `keyword` tách từ và tìm trong
cả toàn văn ("tuổi nghỉ hưu" trả 7.442 văn bản, sắp theo ngày chứ không theo độ liên quan). Thay
vào đó lật hết danh mục (khoảng 172 nghìn văn bản, 500 văn bản mỗi trang), mỗi item đã có sẵn
tiêu đề, số hiệu, cơ quan ban hành, loại văn bản.

Hai bước:
1. Tải danh mục (gọi mạng): mỗi trang lưu `data/raw/catalog/page-NNNN.json`, trang đã có thì bỏ
   qua, nên chạy lại được từ chỗ dừng. Danh mục sắp theo ngày ban hành giảm dần; văn bản mới đăng
   trong lúc lật có thể đẩy lệch trang, nên cuối cùng lệnh so số id duy nhất với `total` và báo.
2. So sánh (offline): văn bản đủ điều kiện là văn bản quy phạm pháp luật theo phân loại của chính
   nguồn (`docType.parentCode = "VBQPPL"`, đề cương mục 2.3), tiêu đề lao động, không phải văn bản
   địa phương. Văn bản hợp nhất, hệ thống hóa, công văn, sắc lệnh chưa phân loại đều bị loại. Văn bản đủ điều kiện mà không
   có trong `discovered.jsonl` ghi vào `data/raw/coverage_gap.jsonl`, kèm các văn bản trong kho có
   cạnh quan hệ với nó (`linked_from`). Không có cạnh nào là lỗ của đồ thị nguồn; có cạnh mà vẫn
   thiếu thì phải soi luật discover.

Lệnh không tải văn bản nào. Từ deviation #18, `discover.py` đọc chính danh mục này làm thêm điểm
xuất phát (`catalog_seeds`), nên sau `make discover` khoảng hở phải về 0; dòng nào còn lại là lỗi.

Cách chạy:
    python -m lawrag.vbpl.coverage              # tải trang còn thiếu rồi so sánh
    python -m lawrag.vbpl.coverage --offline    # chỉ so sánh trên danh mục đã tải
    python -m lawrag.vbpl.coverage --refresh    # tải lại toàn bộ danh mục (snapshot mới)
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.domain import is_labor_title, is_local_text
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import GatewayClient

JsonDict = dict[str, Any]

PAGE_SIZE = 500
# Phân loại "văn bản quy phạm pháp luật" của nguồn; văn bản hợp nhất (VBHN), hệ thống hóa (VBHTH),
# hành chính (VBHC) và văn bản chưa phân loại (công văn, sắc lệnh cũ) không thuộc phạm vi đề cương
NORMATIVE_GROUP = "VBQPPL"


def catalog_dir(store: RawStore) -> Path:
    return store.root / "catalog"


def updates_dir(store: RawStore) -> Path:
    """Kết quả của `vbpl/updates.py`: các văn bản đăng mới hoặc đăng lại sau lần tải danh mục."""
    return catalog_dir(store) / "updates"


def gap_path(store: RawStore) -> Path:
    return store.root / "coverage_gap.jsonl"


def _page_path(store: RawStore, page: int) -> Path:
    return catalog_dir(store) / f"page-{page:04d}.json"


def fetch_catalog(
    client: GatewayClient,
    store: RawStore,
    *,
    page_size: int = PAGE_SIZE,
    refresh: bool = False,
    log=print,
) -> int:
    """Tải mọi trang danh mục còn thiếu; trả về `total` mà nguồn báo."""
    catalog_dir(store).mkdir(parents=True, exist_ok=True)
    first = client.list_documents(page_size=page_size, page_number=1)
    total = int(first.get("total") or 0)
    pages = max(1, math.ceil(total / page_size))
    log(f"catalog total {total}, {pages} pages of {page_size}")
    fetched = 0
    for page in range(1, pages + 1):
        path = _page_path(store, page)
        if path.exists() and not refresh:
            continue
        payload = (
            first if page == 1 else client.list_documents(page_size=page_size, page_number=page)
        )
        store.write_json(path, {"page": page, "total": total, "items": payload.get("items") or []})
        fetched += 1
        if fetched % 25 == 0:
            log(f"  {fetched} pages fetched (page {page}/{pages})")
    log(f"fetched {fetched} pages, {pages - fetched} already on disk")
    return total


def _read_pages(store: RawStore) -> tuple[dict[str, JsonDict], int, str]:
    """Các trang danh mục: id -> item, `total` lớn nhất, `publicDate` mới nhất ('' nếu chưa có)."""
    items: dict[str, JsonDict] = {}
    total = 0
    mark = ""
    for path in sorted(catalog_dir(store).glob("page-*.json")):
        page = store.read_json(path) or {}
        total = max(total, int(page.get("total") or 0))
        for item in page.get("items") or []:
            if item.get("id"):
                items[str(item["id"])] = item
                mark = max(mark, str(item.get("publicDate") or ""))
    return items, total, mark


def pages_mark(store: RawStore) -> str:
    """`publicDate` mới nhất trong các trang danh mục đã tải; '' khi chưa có trang nào."""
    return _read_pages(store)[2]


def read_catalog(store: RawStore) -> tuple[dict[str, JsonDict], int]:
    """Gộp mọi trang đã tải thành id -> item; trả thêm `total` ghi ở trang mới nhất.

    Sau các trang là file của `make update-fetch` (`catalog/updates/`), file sau đè file trước.
    File có `checkpoint` không mới hơn các trang thì bỏ qua: danh mục vừa `--refresh` đã có
    bản mới hơn của các item đó.
    """
    items, total, mark = _read_pages(store)
    for path in sorted(updates_dir(store).glob("*.json")):
        update = store.read_json(path) or {}
        if str(update.get("checkpoint") or "") <= mark:
            continue
        for item in update.get("items") or []:
            if item.get("id"):
                items[str(item["id"])] = item
    return items, total


def _name(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or "")
    return str(value or "")


def is_candidate(item: JsonDict) -> bool:
    """Văn bản mà theo định nghĩa lĩnh vực thì kho phải có."""
    doc_type = item.get("docType")
    if not isinstance(doc_type, dict) or doc_type.get("parentCode") != NORMATIVE_GROUP:
        return False
    title = item.get("title")
    if not is_labor_title(title):
        return False
    return not is_local_text(title, item.get("agencyName"), item.get("docNum"))


def catalog_seeds(store: RawStore) -> list[JsonDict]:
    """Văn bản đủ điều kiện trong danh mục đã tải, ở dạng dòng seed cho discover."""
    catalog, _ = read_catalog(store)
    return [
        {"doc_id": doc_id, "title": item.get("title"), "doc_num": item.get("docNum")}
        for doc_id, item in sorted(catalog.items())
        if is_candidate(item)
    ]


def coverage_gap(
    catalog: dict[str, JsonDict], discovered: Iterable[JsonDict], edges: Iterable[JsonDict]
) -> list[JsonDict]:
    """Văn bản đủ điều kiện mà discover chưa gom, kèm văn bản trong kho có cạnh nối tới nó."""
    known = {str(r["id"]) for r in discovered}
    linked: dict[str, set[str]] = {}
    for edge in edges:
        source, target = str(edge.get("source")), str(edge.get("target"))
        for inside, outside in ((source, target), (target, source)):
            if inside in known and outside not in known:
                linked.setdefault(outside, set()).add(inside)
    rows = []
    for doc_id, item in catalog.items():
        if doc_id in known or not is_candidate(item):
            continue
        rows.append(
            {
                "id": doc_id,
                "docNum": item.get("docNum"),
                "title": item.get("title"),
                "docType": _name(item.get("docType")),
                "agencyName": item.get("agencyName"),
                "effStatus": (item.get("effStatus") or {}).get("code")
                if isinstance(item.get("effStatus"), dict)
                else item.get("effStatus"),
                "issueDate": item.get("issueDate"),
                "linked_from": sorted(linked.get(doc_id, set())),
            }
        )
    rows.sort(key=lambda r: str(r.get("issueDate") or ""), reverse=True)
    return rows


def summarize(catalog: dict[str, JsonDict], total: int, gap: list[JsonDict], log=print) -> None:
    candidates = sum(1 for item in catalog.values() if is_candidate(item))
    log(f"catalog: {len(catalog)} unique ids of {total} reported by the source")
    if total and len(catalog) < total:
        log(f"  {total - len(catalog)} ids missing from the pages (listing shifted while paging)")
    log(f"labor candidates in catalog: {candidates}")
    linked = sum(1 for r in gap if r["linked_from"])
    log(f"labor candidates not discovered: {len(gap)} (linked from corpus: {linked})")
    by_type = Counter(r["docType"] for r in gap)
    log("gap by type: " + ", ".join(f"{k}={v}" for k, v in by_type.most_common()))
    by_decade = Counter((str(r.get("issueDate") or "????")[:3] + "0s") for r in gap)
    log("gap by decade: " + ", ".join(f"{k}={v}" for k, v in sorted(by_decade.items())))
    for row in gap[:30]:
        mark = "linked" if row["linked_from"] else "no edge"
        log(f"  [{mark}] {row['docNum']} | {str(row['title'] or '')[:100]}")


def main(argv: list[str] | None = None, client: GatewayClient | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--offline", action="store_true", help="không gọi mạng, dùng trang đã tải")
    parser.add_argument("--refresh", action="store_true", help="tải lại mọi trang danh mục")
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    # Máy mới: tải danh mục trước khi đòi discovered.jsonl, vì discover cần danh mục làm điểm
    # xuất phát (deviation #18). Kiểm ngược thứ tự thì lần chạy đầu không bao giờ qua được.
    if not args.offline:
        fetch_catalog(client or GatewayClient(), store, refresh=args.refresh)
    catalog, total = read_catalog(store)
    if not catalog:
        raise SystemExit(f"{catalog_dir(store)} trống; bỏ --offline để tải danh mục")
    if not store.discovered.exists():
        print(f"đã có danh mục; {store.discovered} chưa có nên chưa so được độ phủ")
        print("chạy make discover && make crawl, rồi make coverage ARGS=--offline")
        return 0
    gap = coverage_gap(catalog, store.read_jsonl(store.discovered), store.read_jsonl(store.edges))
    store.write_jsonl(gap_path(store), gap)
    summarize(catalog, total, gap)
    print(f"wrote {gap_path(store)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
