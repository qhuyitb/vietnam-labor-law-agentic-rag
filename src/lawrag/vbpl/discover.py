"""Gom danh sách văn bản lao động bằng cách đi theo quan hệ văn bản, mở rộng theo mức liên quan.

Chiến lược (deviation #16, thay cho bản đi theo loại quan hệ với độ sâu cố định):
- Điểm xuất phát: mọi dòng của data/testset/document_list.csv (seed, seed-old, guidance...).
- Mỗi văn bản gọi /doc/{id}/diagram một lần, cache ở data/raw/diagrams/. Diagram liệt kê mọi văn
  bản liên quan ở cả hai chiều, **kèm tiêu đề**, nên quyết định tải hay không được đưa ra trước khi
  tải, dựa trên tiêu đề hàng xóm (`lawrag.domain`).
- Hàng xóm **liên quan** (tiêu đề lao động và không phải văn bản địa phương, hoặc có trong
  document_list.csv) thì tải và mở rộng tiếp, qua **mọi mã quan hệ** trừ mã 7 (hợp nhất, phần lớn
  không có text): hướng dẫn (9) ở mọi tầng, căn cứ ban hành (3), dẫn chiếu (4), sửa đổi, thay thế...
- Hàng xóm không liên quan nhưng **tác động lên hiệu lực** của một văn bản liên quan (chiều vào mã
  1/5/6/10/11/12, ví dụ Luật Doanh nghiệp 2020 sửa Bộ luật Lao động) thì tải làm lá để
  filter_validity có căn cứ, nhưng **không mở rộng** từ nó. Bản cũ lần đầu mở rộng từ các lá này
  nên kéo về cả Luật Hàng hải, Luật Chứng khoán.
- Lặp tới điểm bất động: khi hàng đợi rỗng thì mọi văn bản liên quan được một văn bản đã mở rộng
  nhắc tới đều đã có trong danh sách. Lệnh in số văn bản liên quan còn thiếu (phải bằng 0 nếu
  không chạm cầu dao `--max-docs` hay `--max-depth`) làm bằng chứng.
- Mọi cạnh gặp được đều ghi vào edges.jsonl, kể cả cạnh không mở rộng qua.
- Gặp mã lạ thì dừng cả lần chạy (vocab.UnknownCodeError).

Đầu ra: data/raw/discovered.jsonl (id, depth, nguồn gốc, `expand`) và data/raw/edges.jsonl.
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
from lawrag.domain import is_labor_title, is_local_text
from lawrag.storage.raw import RawStore
from lawrag.vbpl.client import DocumentNotFoundError, GatewayClient, GatewayError
from lawrag.vbpl.vocab import CONSOLIDATION_CODE, VALIDITY_CODES, reference_type

JsonDict = dict[str, Any]

SEED_ROLES = frozenset({"seed", "seed-old"})
DEFAULT_MAX_DEPTH = 8
DEFAULT_MAX_DOCS = 3000


@dataclass
class Discovery:
    docs: dict[str, JsonDict] = field(default_factory=dict)  # id -> dòng ghi ra discovered.jsonl
    edges: list[JsonDict] = field(default_factory=list)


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
            "expand": True,
        }
        queue.append((doc_id, 0))

    stopped = False
    while queue:
        doc_id, depth = queue.popleft()
        if len(result.docs) >= max_docs:
            log(f"circuit breaker: {max_docs} documents reached, stopping expansion")
            stopped = True
            break
        diagram = _diagram(client, store, doc_id, log)
        if diagram is None:
            continue
        expand = result.docs[doc_id]["expand"]

        for direction, key in (("in", "documentNamesBySource"), ("out", "documentNamesByType")):
            for code, item in _entries(diagram, key):
                other = str(item["id"])
                source, target = (other, doc_id) if direction == "in" else (doc_id, other)
                result.edges.append(
                    {
                        "source": source,
                        "target": target,
                        "code": code,
                        "seen_on": doc_id,
                        "dir": direction,
                    }
                )
                if not expand or code == CONSOLIDATION_CODE or other in result.docs:
                    continue
                if is_relevant(item, listed):
                    _enqueue(result, queue, other, depth, max_depth, code, doc_id, item, True)
                elif direction == "in" and code in VALIDITY_CODES:
                    # văn bản tác động lên hiệu lực của một văn bản lao động: tải làm lá
                    _enqueue(result, queue, other, depth, max_depth, code, doc_id, item, False)

    missing = 0 if stopped else closure_gap(store, result, listed)
    log(f"discovered {len(result.docs)} documents, {len(result.edges)} edges")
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
        for key in ("documentNamesBySource", "documentNamesByType"):
            for code, item in _entries(diagram, key):
                other = str(item["id"])
                if code != CONSOLIDATION_CODE and other not in result.docs:
                    if is_relevant(item, listed):
                        gap.add(other)
    return len(gap)


def _enqueue(result, queue, other, depth, max_depth, code, from_id, item, expand) -> None:
    if depth + 1 > max_depth:
        return
    result.docs[other] = {
        "id": other,
        "depth": depth + 1,
        "origin": "relation",
        "via_code": code,
        "from_id": from_id,
        "is_seed_law": False,
        "expand": expand,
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
    except GatewayError as exc:
        log(f"  [{doc_id}] diagram failed: {exc}")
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
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    result = discover(
        GatewayClient(),
        store,
        load_seeds(args.seeds),
        max_depth=args.max_depth,
        max_docs=args.max_docs,
    )
    write_outputs(store, result)
    by_depth: dict[int, int] = {}
    for row in result.docs.values():
        by_depth[row["depth"]] = by_depth.get(row["depth"], 0) + 1
    print("documents by depth: " + ", ".join(f"{d}={n}" for d, n in sorted(by_depth.items())))
    leaves = sum(1 for row in result.docs.values() if not row["expand"])
    print(f"relevant (expanded): {len(result.docs) - leaves}, validity leaves: {leaves}")
    print(f"wrote {store.discovered} and {store.edges}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
