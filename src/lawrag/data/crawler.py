"""Fetch raw JSON (document + history) for every discovered id into data/raw.

Idempotent and resumable: an existing docs/{id}.json is the checkpoint, so re-running only
fetches what is missing. Permanent failures (4xx) go to failed_ids.txt and are skipped next time
unless --retry-failures is given. Nothing is ever deleted; use --refresh to overwrite.

Each fetched document adds one row to manifest.jsonl with the metadata the later phases filter
on (docNum, effStatus code, dates, content length, number of prov-article tags) and the
snapshot_date from settings, so the corpus can say "as of when".

Usage:
    python -m lawrag.data.crawler                # ids from data/raw/discovered.jsonl
    python -m lawrag.data.crawler --ids 139264 175027
    python -m lawrag.data.crawler --limit 20     # try a slice first
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from lawrag.config import get_settings
from lawrag.data.api_client import (
    DocumentNotFoundError,
    GatewayClient,
    GatewayError,
    content_html,
    count_prov_articles,
)
from lawrag.data.storage import RawStore
from lawrag.data.vocab import UnknownCodeError, eff_status

JsonDict = dict[str, Any]


def manifest_row(doc_id: str, doc: JsonDict, snapshot_date: str) -> JsonDict:
    html = content_html(doc)
    status = doc.get("effStatus") or {}
    code = status.get("code") if isinstance(status, dict) else None
    try:
        effect = eff_status(code).effect if code else None
    except UnknownCodeError:
        effect = "UNKNOWN_CODE"
    doc_type = doc.get("docType") or {}
    return {
        "id": doc_id,
        "docNum": doc.get("docNum"),
        "title": doc.get("title"),
        "docType": doc_type.get("name") if isinstance(doc_type, dict) else doc_type,
        "agencyName": doc.get("agencyName"),
        "issueDate": doc.get("issueDate"),
        "effFrom": doc.get("effFrom"),
        "effTo": doc.get("effTo"),
        "effStatusCode": code,
        "effStatusEffect": effect,
        "isConsolidatedDocument": doc.get("isConsolidatedDocument"),
        "hasContent": doc.get("hasContent"),
        "content_chars": len(html),
        "prov_article_count": count_prov_articles(html),
        "references_len": len(doc.get("references") or []),
        "snapshot_date": snapshot_date,
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def crawl(
    client: GatewayClient,
    store: RawStore,
    doc_ids: list[str],
    *,
    snapshot_date: str,
    limit: int = 0,
    refresh: bool = False,
    retry_failures: bool = False,
    log=print,
) -> dict[str, int]:
    store.ensure()
    known_bad = set() if retry_failures else store.failed_ids()
    stats = {"fetched": 0, "skipped": 0, "gone": 0, "failed": 0, "empty_body": 0}

    for doc_id in doc_ids:
        if limit and stats["fetched"] >= limit:
            break
        doc_path = store.docs / f"{doc_id}.json"
        if doc_id in known_bad or (doc_path.exists() and not refresh):
            stats["skipped"] += 1
            continue
        try:
            doc = client.get_document(doc_id)
            history = client.get_history(doc_id)
        except DocumentNotFoundError as exc:
            store.record_failure(doc_id, "doc", str(exc))
            stats["gone"] += 1
            log(f"  [{doc_id}] gone upstream (4xx)")
            continue
        except GatewayError as exc:
            stats["failed"] += 1
            log(f"  [{doc_id}] failed: {exc}")
            continue

        store.write_json(doc_path, doc)
        store.write_json(store.history / f"{doc_id}.json", history)
        row = manifest_row(doc_id, doc, snapshot_date)
        store.append_jsonl(store.manifest, row)
        stats["fetched"] += 1
        if row["content_chars"] == 0:
            stats["empty_body"] += 1
        if stats["fetched"] % 50 == 0:
            log(f"  {stats['fetched']} fetched | gone {stats['gone']} | failed {stats['failed']}")

    log(
        f"fetched {stats['fetched']}, skipped {stats['skipped']}, gone {stats['gone']}, "
        f"failed {stats['failed']}, empty body {stats['empty_body']}"
    )
    return stats


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--raw-dir", type=Path, default=settings.raw_dir)
    parser.add_argument("--ids", nargs="*", help="explicit ids; default reads discovered.jsonl")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--refresh", action="store_true", help="re-fetch even if the file exists")
    parser.add_argument("--retry-failures", action="store_true")
    args = parser.parse_args(argv)

    store = RawStore(args.raw_dir)
    if args.ids:
        doc_ids = [str(i) for i in args.ids]
    else:
        doc_ids = [str(r["id"]) for r in store.read_jsonl(store.discovered)]
        if not doc_ids:
            raise SystemExit(
                f"{store.discovered} is empty; run python -m lawrag.data.discover first"
            )
    crawl(
        GatewayClient(),
        store,
        doc_ids,
        snapshot_date=settings.snapshot_date,
        limit=args.limit,
        refresh=args.refresh,
        retry_failures=args.retry_failures,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
