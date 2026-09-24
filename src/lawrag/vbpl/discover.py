"""Gom danh sách văn bản lao động bằng cách đi theo quan hệ văn bản, mở rộng theo mức liên quan.

Chiến lược (deviation #16, thay cho bản đi theo loại quan hệ với độ sâu cố định):
- Điểm xuất phát: mọi dòng của data/testset/document_list.csv (seed, seed-old, guidance...).
- **Mở rộng theo vai trò, không theo trạng thái "có trong danh sách"** (tài liệu review nhóm,
  2026-09-24): chỉ luật gốc (`role` seed, seed-old) và văn bản có tiêu đề lao động (`title`, kể cả
  gốc lấy từ danh mục) là đầu mối để đi tiếp. Dòng `role=guidance` của document_list.csv, hàng xóm
  hướng dẫn (mã 9), căn cứ (mã 3) và lá hiệu lực chỉ được thêm vào rồi dừng. "listed" không phải
  vai trò, chỉ nghĩa là văn bản đã có trong document_list.csv. Đo offline trên diagram đã cache:
  mở rộng từ văn bản hướng dẫn không thêm văn bản lao động nào, chỉ kéo về 31 văn bản ngoài lĩnh
  vực chỉ tình cờ sửa đổi một văn bản hướng dẫn (mục lục ngân sách, kinh doanh đa cấp...). Văn bản
  dừng vẫn được gọi diagram, nên cạnh hiệu lực của nó vẫn có trong edges.jsonl.
- Mỗi văn bản gọi /doc/{id}/diagram một lần, cache ở data/raw/diagrams/. Diagram liệt kê mọi văn
  bản liên quan ở cả hai chiều, **kèm tiêu đề**, nên quyết định tải hay không được đưa ra trước khi
  tải, dựa trên tiêu đề hàng xóm (`lawrag.domain`).
- Hàng xóm có **tiêu đề lao động** và không phải văn bản địa phương thì tải và mở rộng tiếp, qua
  **mọi mã quan hệ** trừ mã 7 (hợp nhất, phần lớn không có text): hướng dẫn (9), căn cứ ban hành
  (3), dẫn chiếu (4), sửa đổi, thay thế...
- Hàng xóm không liên quan nhưng **tác động lên hiệu lực** của một văn bản liên quan (chiều vào mã
  1/5/6/10/11/12, ví dụ Luật Doanh nghiệp 2020 sửa Bộ luật Lao động) thì tải làm lá để
  filter_validity có căn cứ, nhưng **không mở rộng** từ nó. Bản cũ lần đầu mở rộng từ các lá này
  nên kéo về cả Luật Hàng hải, Luật Chứng khoán.
- Hàng xóm có tiêu đề không chứa từ khóa vẫn được coi là liên quan nếu **quan hệ** nói vậy, khi
  văn bản chủ là văn bản **lõi** (`is_core`: có trong document_list.csv, là một luật lao động, hoặc
  tiêu đề nhắc tên một luật lao động): hàng xóm hướng dẫn nó (chiều vào mã 9), hoặc lấy nó làm căn
  cứ ban hành khi nó là luật (chiều vào mã 3). Cả hai chỉ được tải, không mở rộng. Nguồn ghi quan hệ hướng dẫn không nhất quán: NĐ
  135/2020 "Quy định về tuổi nghỉ hưu" nối với Bộ luật Lao động bằng mã 3, không phải mã 9.
  Chỉ xét trên văn bản lõi vì tiêu đề chứa từ khóa chưa đủ: NĐ 204/2004 "chế độ tiền lương đối với
  cán bộ, công chức" có 89 văn bản hướng dẫn về lương công chức, thuế, dự toán xây dựng.
  Luật/Bộ luật và văn bản địa phương không vào theo đường này (luật không hướng dẫn luật; Bộ luật
  Tố tụng dân sự bị nguồn ghi là văn bản hướng dẫn Bộ luật Lao động).
  Văn bản vào bằng mã 3 (`basis`) được tải nhưng **không mở rộng**: rất nhiều nghị định liệt kê
  Bộ luật Lao động trong phần căn cứ (thi hành án hình sự, tinh giản biên chế, đăng ký doanh
  nghiệp), không tách được bằng tiêu đề. Giữ hay loại khỏi kho là việc của `processing/scope.py`.
- Điểm xuất phát thứ hai (deviation #18): mọi văn bản trong danh mục toàn bộ của nguồn
  (`data/raw/catalog/`, do `make coverage` tải) là văn bản quy phạm pháp luật trung ương có tiêu đề
  lao động, `origin="catalog"`. Lý do: vbpl không ghi quan hệ cho mọi văn bản; `make coverage`
  ngày 2026-09-24 thấy 544 văn bản như vậy mà đồ thị không nối tới (NĐ 105/2026 hướng dẫn Luật
  Công đoàn về tài chính công đoàn, NQ 78/2025/UBTVQH15 về BHXH của chủ hộ kinh doanh). Chúng
  không phải văn bản lõi: tiêu đề có từ khóa không đủ để kéo theo văn bản hướng dẫn chúng.
  Chưa có danh mục thì bước này bỏ qua; `--no-catalog` để tắt.
- Lặp tới điểm bất động: khi hàng đợi rỗng thì mọi văn bản liên quan được một văn bản đã mở rộng
  nhắc tới đều đã có trong danh sách. Lệnh in số văn bản liên quan còn thiếu (phải bằng 0 nếu
  không chạm cầu dao `--max-docs` hay `--max-depth`) làm bằng chứng. Khi cầu dao bật hoặc có
  diagram tải lỗi (mạng, 5xx) thì con số này không kiểm được: lệnh in `unknown` và trả mã lỗi 1.
- Mọi cạnh gặp được đều ghi vào edges.jsonl, kể cả cạnh không mở rộng qua.
- Gặp mã lạ thì dừng cả lần chạy (vocab.UnknownCodeError).

Đầu ra: data/raw/discovered.jsonl (id, depth, nguồn gốc, `relevance`, `expand`) và
data/raw/edges.jsonl. `relevance` cho biết vì sao văn bản được lấy: `listed` (document_list.csv),
`title` (tiêu đề lao động, mở rộng), `guidance` (hướng dẫn văn bản lõi, không mở rộng), `basis`
(lấy luật lao động làm căn cứ, không mở rộng), `leaf` (chỉ tác động lên hiệu lực, không mở rộng).
`expand` cho biết văn bản có là đầu mối để đi tiếp hay không. `processing/scope.py` đọc trường này.
Chạy lại sẽ dựng lại hai file đó; diagram đã cache được dùng lại, không xóa gì.

Cách chạy:
    python -m lawrag.vbpl.discover
    python -m lawrag.vbpl.discover --max-depth 6 --max-docs 3000
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.domain import is_labor_title, is_law_title, is_local_text, names_labor_law
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import DocumentNotFoundError, GatewayClient, GatewayError
from lawrag.vbpl.coverage import catalog_seeds
from lawrag.vbpl.vocab import CONSOLIDATION_CODE, GUIDANCE_CODE, VALIDITY_CODES, reference_type

JsonDict = dict[str, Any]

SEED_ROLES = frozenset({"seed", "seed-old"})
DEFAULT_MAX_DEPTH = 8
DEFAULT_MAX_DOCS = 5000
# Mã 3 "Căn cứ ban hành": chiều vào của một luật là các văn bản ban hành dựa trên luật đó.
BASIS_CODE = 3
# Lý do liên quan cho phép mở rộng tiếp; `guidance`, `basis`, `leaf` thì chỉ tải (ADD, STOP).
# Dòng document_list.csv mở rộng theo `role` (SEED_ROLES), không theo nhãn `listed`.
EXPANDING = frozenset({"title"})
# Thứ tự mạnh yếu của nhãn `relevance`, mạnh nhất đứng đầu
RANK = {name: i for i, name in enumerate(("listed", "title", "guidance", "basis", "leaf"))}


@dataclass
class Discovery:
    docs: dict[str, JsonDict] = field(default_factory=dict)  # id -> dòng ghi ra discovered.jsonl
    edges: list[JsonDict] = field(default_factory=list)
    # Id có diagram tải lỗi tạm thời (mạng, 5xx): chưa mở rộng được, chạy lại để thử lại
    failed: list[str] = field(default_factory=list)
    stopped: bool = False  # cầu dao --max-docs đã bật


def load_seeds(csv_path: Path) -> list[JsonDict]:
    """Mọi dòng có doc_id của document_list.csv; phải có ít nhất một luật gốc (seed/seed-old)."""
    with csv_path.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("doc_id")]
    if not any(r.get("role") in SEED_ROLES for r in rows):
        raise SystemExit(f"no seed rows (role in {sorted(SEED_ROLES)}) in {csv_path}")
    return rows


def is_relevant(item: JsonDict, listed: set[str]) -> bool:
    """Hàng xóm đáng tải và mở rộng: có trong document_list.csv, hoặc lao động trung ương."""
    if str(item.get("id")) in listed:
        return True
    name = item.get("name") or item.get("title") or ""
    return is_labor_title(name) and not is_local_text(name)


def is_core(row: JsonDict, listed: set[str]) -> bool:
    """Văn bản lõi của lĩnh vực: quan hệ hướng dẫn/căn cứ vào nó đủ để coi hàng xóm là liên quan."""
    title = row.get("title")
    if str(row.get("id")) in listed or names_labor_law(title):
        return True
    return is_law_title(title, row.get("docNum")) and is_labor_title(title)


def relevance(
    item: JsonDict, code: int, direction: str, host: JsonDict, listed: set[str]
) -> str | None:
    """Vì sao hàng xóm `item` của văn bản `host` (đã mở rộng) đáng tải; None nếu không.

    Không xét lá hiệu lực, việc đó ở vòng lặp chính.
    """
    if is_relevant(item, listed):
        return "listed" if str(item.get("id")) in listed else "title"
    if direction != "in" or not is_core(host, listed):
        return None
    name = item.get("name") or item.get("title") or ""
    if is_local_text(name) or is_law_title(name):
        return None
    if code == GUIDANCE_CODE:
        return "guidance"
    if code == BASIS_CODE and is_law_title(host.get("title"), host.get("docNum")):
        return "basis"
    return None


def _entries(diagram: JsonDict, key: str) -> list[tuple[int, JsonDict]]:
    """Duỗi diagram[key] = {mã: [item, ...]} thành từng cặp (mã, item), kiểm tra mã hợp lệ."""
    out: list[tuple[int, JsonDict]] = []
    for raw_code, items in (diagram.get(key) or {}).items():
        code = reference_type(raw_code).code  # gặp mã mới sẽ ném UnknownCodeError
        for item in items or []:
            if isinstance(item, dict) and item.get("id"):
                out.append((code, item))
    return out


def _label(item: JsonDict) -> JsonDict:
    """Tiêu đề hàng xóm lấy từ diagram (`name`), để soát discovered.jsonl không cần mở raw."""
    return {"title": item.get("name") or item.get("title")}


def discover(
    client: GatewayClient,
    store: RawStore,
    seeds: list[JsonDict],
    *,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_docs: int = DEFAULT_MAX_DOCS,
    catalog: list[JsonDict] | None = None,
    log=print,
) -> Discovery:
    store.ensure()
    result = Discovery()
    queue: deque[tuple[str, int]] = deque()
    listed = {str(r["doc_id"]).strip() for r in seeds}

    for row in seeds:
        doc_id = str(row["doc_id"]).strip()
        result.docs[doc_id] = {
            "id": doc_id,
            "depth": 0,
            "origin": "seed" if row.get("role") in SEED_ROLES else "listed",
            "via_code": None,
            "from_id": None,
            "title": row.get("title"),
            "docNum": row.get("doc_num"),
            "is_seed_law": row.get("role") in SEED_ROLES,
            "relevance": "listed",
            "expand": row.get("role") in SEED_ROLES,
        }
        queue.append((doc_id, 0))

    # Văn bản lao động trong danh mục nguồn mà đồ thị quan hệ có thể không nối tới
    for row in catalog or []:
        doc_id = str(row["doc_id"]).strip()
        if doc_id in result.docs:
            continue
        result.docs[doc_id] = {
            "id": doc_id,
            "depth": 0,
            "origin": "catalog",
            "via_code": None,
            "from_id": None,
            "title": row.get("title"),
            "docNum": row.get("doc_num"),
            "is_seed_law": False,
            "relevance": "title",
            "expand": True,
        }
        queue.append((doc_id, 0))

    walked: set[str] = (
        set()
    )  # văn bản đã ghi cạnh; văn bản được nâng từ lá thì đi lại, không ghi lại
    while queue:
        doc_id, depth = queue.popleft()
        if len(result.docs) >= max_docs:
            log(f"circuit breaker: {max_docs} documents reached, stopping expansion")
            result.stopped = True
            break
        try:
            diagram = _diagram(client, store, doc_id, log)
        except GatewayError as exc:
            result.failed.append(doc_id)
            log(f"  [{doc_id}] diagram failed: {exc}")
            continue
        if diagram is None:
            continue
        host = result.docs[doc_id]
        expand = host["expand"]
        first_walk = doc_id not in walked
        walked.add(doc_id)

        for direction, key in (("in", "documentNamesBySource"), ("out", "documentNamesByType")):
            for code, item in _entries(diagram, key):
                other = str(item["id"])
                source, target = (other, doc_id) if direction == "in" else (doc_id, other)
                if first_walk:
                    result.edges.append(
                        {
                            "source": source,
                            "target": target,
                            "code": code,
                            "seen_on": doc_id,
                            "dir": direction,
                        }
                    )
                if not expand or code == CONSOLIDATION_CODE:
                    continue
                why = relevance(item, code, direction, host, listed)
                if other in result.docs:
                    row = result.docs[other]
                    if why is not None and RANK[why] < RANK.get(row["relevance"], len(RANK)):
                        # Nhãn lấy mức mạnh nhất qua mọi cạnh, không theo thứ tự gặp: TT 26/2016/TT-BYT
                        # vừa là căn cứ (mã 3) vừa là hướng dẫn (mã 9) của Luật ATVSLĐ; gặp mã 3
                        # trước thì từng bị gắn `basis` rồi bị scope loại
                        row.update(relevance=why, via_code=code, from_id=doc_id)
                        if why in EXPANDING and not row["expand"]:
                            row["expand"] = True
                            queue.append((other, row["depth"]))
                    continue
                if why is None and direction == "in" and code in VALIDITY_CODES:
                    # văn bản tác động lên hiệu lực của một văn bản lao động: tải làm lá
                    why = "leaf"
                if why is not None:
                    _enqueue(result, queue, other, depth, max_depth, code, doc_id, item, why)

    log(f"discovered {len(result.docs)} documents, {len(result.edges)} edges")
    if result.failed:
        log(
            f"diagram failed: {len(result.failed)} (run discover again; cached diagrams are reused)"
        )
    if result.stopped or result.failed:
        # Văn bản chưa mở rộng được thì không biết nó còn nhắc tới gì: không được báo 0
        log("relevant documents referenced but not discovered: unknown")
    else:
        missing = closure_gap(store, result, listed)
        log(f"relevant documents referenced but not discovered: {missing}")
    return result


def closure_gap(store: RawStore, result: Discovery, listed: set[str]) -> int:
    """Số văn bản liên quan được một văn bản đã mở rộng nhắc tới mà chưa có trong danh sách.

    Bằng 0 là đã tới điểm bất động; khác 0 chỉ khi `--max-depth` chặn đường mở rộng.
    """
    gap: set[str] = set()
    for doc_id, row in result.docs.items():
        if not row["expand"]:
            continue
        diagram = store.read_json(store.diagrams / f"{doc_id}.json") or {}
        for direction, key in (("in", "documentNamesBySource"), ("out", "documentNamesByType")):
            for code, item in _entries(diagram, key):
                other = str(item["id"])
                if code != CONSOLIDATION_CODE and other not in result.docs:
                    if relevance(item, code, direction, row, listed):
                        gap.add(other)
    return len(gap)


def _enqueue(result, queue, other, depth, max_depth, code, from_id, item, why) -> None:
    if depth + 1 > max_depth:
        return
    result.docs[other] = {
        "id": other,
        "depth": depth + 1,
        "origin": "relation",
        "via_code": code,
        "from_id": from_id,
        "is_seed_law": False,
        "relevance": why,
        "expand": why in EXPANDING,
        **_label(item),
    }
    queue.append((other, depth + 1))


def _diagram(client: GatewayClient, store: RawStore, doc_id: str, log) -> JsonDict | None:
    path = store.diagrams / f"{doc_id}.json"
    cached = store.read_json(path)
    if cached is not None:
        return cached
    try:
        diagram = client.get_diagram(doc_id)
    except DocumentNotFoundError as exc:
        store.record_failure(doc_id, "diagram", str(exc))
        log(f"  [{doc_id}] gone upstream (4xx), skipped")
        return None
    store.write_json(path, diagram)
    return diagram


def write_outputs(store: RawStore, result: Discovery) -> None:
    rows = sorted(result.docs.values(), key=lambda r: (r["depth"], str(r["id"])))
    store.write_jsonl(store.discovered, rows)
    store.write_jsonl(store.edges, result.edges)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--seeds", type=Path, default=settings.document_list_path)
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--max-depth", type=int, default=DEFAULT_MAX_DEPTH)
    parser.add_argument(
        "--max-docs",
        type=int,
        default=DEFAULT_MAX_DOCS,
        help="cầu dao an toàn, không phải giới hạn phạm vi",
    )
    parser.add_argument(
        "--no-catalog",
        action="store_true",
        help="không dùng danh mục data/raw/catalog làm điểm xuất phát (chỉ đi theo quan hệ)",
    )
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    catalog = [] if args.no_catalog else catalog_seeds(store)
    print(
        f"catalog seeds: {len(catalog)}" if catalog else "catalog seeds: none (no data/raw/catalog)"
    )
    result = discover(
        GatewayClient(),
        store,
        load_seeds(args.seeds),
        max_depth=args.max_depth,
        max_docs=args.max_docs,
        catalog=catalog,
    )
    write_outputs(store, result)
    by_depth: dict[int, int] = {}
    for row in result.docs.values():
        by_depth[row["depth"]] = by_depth.get(row["depth"], 0) + 1
    print("documents by depth: " + ", ".join(f"{d}={n}" for d, n in sorted(by_depth.items())))
    leaves = sum(1 for row in result.docs.values() if not row["expand"])
    print(f"expanded: {len(result.docs) - leaves}, fetched only (basis + leaf): {leaves}")
    print(f"wrote {store.discovered} and {store.edges}")
    by_reason: dict[str, int] = {}
    for row in result.docs.values():
        by_reason[row["relevance"]] = by_reason.get(row["relevance"], 0) + 1
    print("documents by relevance: " + ", ".join(f"{k}={v}" for k, v in sorted(by_reason.items())))
    # Không kiểm được độ phủ thì trả mã lỗi để make dừng, không lặng lẽ đi tiếp sang crawl
    return 1 if result.failed or result.stopped else 0


if __name__ == "__main__":
    sys.exit(main())
