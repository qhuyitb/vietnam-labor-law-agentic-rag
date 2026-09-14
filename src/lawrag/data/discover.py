"""Discover the labor-law document set by walking relations from the seed laws.

Strategy (docs/notes/vbpl-survey.md section 8):
- Seeds come from data/testset/document_list.csv, rows with role in {seed, seed-old}.
- For every document we fetch /doc/{id}/diagram (cached in data/raw/diagrams/).
- Inbound relations (documentNamesBySource = "who acted on me"):
    * on a seed law: follow code 9 (decrees/circulars implementing it) and the validity codes
      1/5/6/10/11/12 (what amended/replaced/repealed it);
    * on any other document: follow the validity codes only. Following code 9 inbound from a
      decree would pull in every circular of every ministry; from a non-law it is not bounded.
- Outbound relations (documentNamesByType = "what I acted on"): follow codes 1/10/12 for every
  document, so the older versions a new decree replaced are in the corpus too (needed for the
  validity question group).
- Codes 3/4/8/14 (open citation) and 7 (consolidated) are recorded as edges, never expanded.
- Unknown codes stop the run (vocab.UnknownCodeError).

Output: data/raw/discovered.jsonl (id, depth, origin) and data/raw/edges.jsonl.
Re-running rebuilds both from the seeds; cached diagrams are reused, nothing is deleted.

Usage:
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
    docs: dict[str, JsonDict] = field(default_factory=dict)  # id -> row for discovered.jsonl
    edges: list[JsonDict] = field(default_factory=list)


def load_seeds(csv_path: Path) -> list[JsonDict]:
    with csv_path.open(encoding="utf-8", newline="") as fh:
        rows = [r for r in csv.DictReader(fh) if r.get("role") in SEED_ROLES and r.get("doc_id")]
    if not rows:
        raise SystemExit(f"no seed rows (role in {sorted(SEED_ROLES)}) in {csv_path}")
    return rows


def _entries(diagram: JsonDict, key: str) -> list[tuple[int, JsonDict]]:
    """Flatten diagram[key] = {code: [item, ...]} into (code, item), validating each code."""
    out: list[tuple[int, JsonDict]] = []
    for raw_code, items in (diagram.get(key) or {}).items():
        code = reference_type(raw_code).code  # raises UnknownCodeError on a new code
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
        "--max-docs", type=int, default=2000, help="circuit breaker, not a scope limit"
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
