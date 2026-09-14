"""Gom danh sách văn bản lao động bằng cách đi theo quan hệ văn bản từ các luật gốc.

Chiến lược (docs/notes/vbpl-survey.md mục 8):
- Seed lấy từ data/testset/document_list.csv, các dòng có role là seed hoặc seed-old.
- Mỗi văn bản đều gọi /doc/{id}/diagram một lần, kết quả cache ở data/raw/diagrams/.
- Quan hệ chiều vào (documentNamesBySource, nghĩa là "ai tác động lên tôi"):
    * trên luật gốc: đi theo mã 9 (nghị định, thông tư hướng dẫn luật đó) và nhóm mã thay đổi
      hiệu lực 1/5/6/10/11/12 (văn bản sửa đổi, thay thế, bãi bỏ nó);
    * trên văn bản khác: chỉ đi theo nhóm mã thay đổi hiệu lực. Đi theo mã 9 chiều vào từ một
      nghị định sẽ kéo về thông tư của mọi bộ ngành, phạm vi không còn hữu hạn.
- Quan hệ chiều ra (documentNamesByType, "tôi tác động lên ai"): đi theo mã 1/10/12 với mọi văn
  bản, để bản cũ bị một nghị định mới thay thế cũng nằm trong kho (cần cho nhóm câu hỏi hiệu lực).
- Mã 3/4/8/14 (trích dẫn mở) và mã 7 (hợp nhất) vẫn được ghi thành cạnh nhưng không mở rộng qua.
- Gặp mã lạ thì dừng cả lần chạy (vocab.UnknownCodeError).

Đầu ra: data/raw/discovered.jsonl (id, depth, nguồn gốc) và data/raw/edges.jsonl.
Chạy lại sẽ dựng lại hai file đó từ seed; diagram đã cache được dùng lại, không xóa gì.

Cách chạy:
    python -m lawrag.data.discover
    python -m lawrag.data.discover --max-depth 2 --max-docs 500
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
from lawrag.data.api_client import DocumentNotFoundError, GatewayClient, GatewayError
from lawrag.data.storage import RawStore
from lawrag.data.vocab import GUIDANCE_CODE, VALIDITY_CODES, reference_type

JsonDict = dict[str, Any]

SEED_ROLES = frozenset({"seed", "seed-old"})
OUTBOUND_FOLLOW: frozenset[int] = frozenset({1, 10, 12})


@dataclass
class Discovery:
    docs: dict[str, JsonDict] = field(default_factory=dict)  # id -> dòng ghi ra discovered.jsonl
    edges: list[JsonDict] = field(default_factory=list)


def load_seeds(csv_path: Path) -> list[JsonDict]:
    with csv_path.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("role") in SEED_ROLES and r.get("doc_id")]
    if not rows:
        raise SystemExit(f"no seed rows (role in {sorted(SEED_ROLES)}) in {csv_path}")
    return rows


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
    return {k: item.get(k) for k in ("id", "title", "docNum", "docType", "effStatus") if k in item}


def discover(
    client: GatewayClient,
    store: RawStore,
    seeds: list[JsonDict],
    *,
    max_depth: int = 3,
    max_docs: int = 2000,
    log=print,
) -> Discovery:
    store.ensure()
    result = Discovery()
    queue: deque[tuple[str, int]] = deque()

    for row in seeds:
        doc_id = str(row["doc_id"]).strip()
        result.docs[doc_id] = {
            "id": doc_id,
            "depth": 0,
            "origin": "seed",
            "via_code": None,
            "from_id": None,
            "title": row.get("title"),
            "docNum": row.get("doc_num"),
            "is_seed_law": row.get("role") in SEED_ROLES,
        }
        queue.append((doc_id, 0))

    seen_ids = set(result.docs)
    while queue:
        doc_id, depth = queue.popleft()
        if len(result.docs) >= max_docs:
            log(f"circuit breaker: {max_docs} documents reached, stopping expansion")
            break
        diagram = _diagram(client, store, doc_id, log)
        if diagram is None:
            continue
        is_seed = result.docs[doc_id]["is_seed_law"]
        inbound_follow = VALIDITY_CODES | ({GUIDANCE_CODE} if is_seed else set())

        for code, item in _entries(diagram, "documentNamesBySource"):
            other = str(item["id"])
            result.edges.append(
                {"source": other, "target": doc_id, "code": code, "seen_on": doc_id, "dir": "in"}
            )
            if code in inbound_follow:
                _enqueue(result, queue, seen_ids, other, depth, max_depth, code, doc_id, item)

        for code, item in _entries(diagram, "documentNamesByType"):
            other = str(item["id"])
            result.edges.append(
                {"source": doc_id, "target": other, "code": code, "seen_on": doc_id, "dir": "out"}
            )
            if code in OUTBOUND_FOLLOW:
                _enqueue(result, queue, seen_ids, other, depth, max_depth, code, doc_id, item)

    log(f"discovered {len(result.docs)} documents, {len(result.edges)} edges")
    return result


def _enqueue(result, queue, seen_ids, other, depth, max_depth, code, from_id, item) -> None:
    if other in seen_ids or depth + 1 > max_depth:
        return
    seen_ids.add(other)
    result.docs[other] = {
        "id": other,
        "depth": depth + 1,
        "origin": "relation",
        "via_code": code,
        "from_id": from_id,
        "is_seed_law": False,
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
    parser.add_argument("--max-depth", type=int, default=3)
    parser.add_argument(
        "--max-docs", type=int, default=2000, help="cầu dao an toàn, không phải giới hạn phạm vi"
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
    print(f"wrote {store.discovered} and {store.edges}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
