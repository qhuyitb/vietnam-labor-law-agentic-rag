"""Layout of data/raw: one JSON file per document per endpoint, never deleted by any step.

data/raw/
  docs/{id}.json         GET /doc/{id}
  history/{id}.json      GET /doc/{id}/history
  diagrams/{id}.json     GET /doc/{id}/diagram
  discovered.jsonl       output of discover: one row per document in scope, with its origin
  edges.jsonl            output of discover: relation edges seen while expanding
  manifest.jsonl         output of crawler: one row per fetched document (metadata summary)
  failed_ids.txt         permanent failures (4xx) with reason, appended, never retried by default
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

JsonDict = dict[str, Any]


@dataclass(frozen=True)
class RawStore:
    root: Path

    @property
    def docs(self) -> Path:
        return self.root / "docs"

    @property
    def history(self) -> Path:
        return self.root / "history"

    @property
    def diagrams(self) -> Path:
        return self.root / "diagrams"

    @property
    def discovered(self) -> Path:
        return self.root / "discovered.jsonl"

    @property
    def edges(self) -> Path:
        return self.root / "edges.jsonl"

    @property
    def manifest(self) -> Path:
        return self.root / "manifest.jsonl"

    @property
    def failed(self) -> Path:
        return self.root / "failed_ids.txt"

    def ensure(self) -> None:
        for d in (self.docs, self.history, self.diagrams):
            d.mkdir(parents=True, exist_ok=True)

    # ---- json files ------------------------------------------------------

    @staticmethod
    def read_json(path: Path) -> JsonDict | None:
        if not path.exists():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def write_json(path: Path, payload: JsonDict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # ---- jsonl -----------------------------------------------------------------

    @staticmethod
    def read_jsonl(path: Path) -> Iterator[JsonDict]:
        if not path.exists():
            return
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)

    @staticmethod
    def write_jsonl(path: Path, rows: Iterable[JsonDict]) -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        n = 0
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                n += 1
        return n

    @staticmethod
    def append_jsonl(path: Path, row: JsonDict) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    # ---- failures ----------------------------------------------------------------

    def failed_ids(self) -> set[str]:
        if not self.failed.exists():
            return set()
        return {
            line.split("\t", 1)[0].strip()
            for line in self.failed.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }

    def record_failure(self, doc_id: str, stage: str, reason: str) -> None:
        self.failed.parent.mkdir(parents=True, exist_ok=True)
        with self.failed.open("a", encoding="utf-8") as fh:
            fh.write(f"{doc_id}\t{stage}\t{reason}\n")
