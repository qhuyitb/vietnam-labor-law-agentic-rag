"""Test lệnh dựng tri thức: quan hệ, hiệu lực cấp Điều, thuật ngữ, danh sách mâu thuẫn."""

from __future__ import annotations

import json
from pathlib import Path

from lawrag.processing.knowledge import main
from lawrag.storage.raw import RawStore

DEFINITION_HTML = (
    '<p class="prov-article">Điều 3. Giải thích từ ngữ</p>'
    '<p class="prov-clause">1. Người lao động là người làm việc cho người sử dụng lao động.</p>'
)


def seed(tmp_path: Path) -> RawStore:
    store = RawStore(tmp_path / "raw")
    store.ensure()
    store.write_json(
        store.docs / "139264.json",
        {
            "id": "139264",
            "docNum": "45/2019/QH14",
            "title": "Bộ luật Lao động",
            "docType": {"name": "Luật"},
            "effStatus": {"code": "HHL1P"},
            "effFrom": "2021-01-01T00:00:00",
            "effTo": None,
            "documentContent": {"content": DEFINITION_HTML},
        },
    )
    store.write_json(
        store.history / "139264.json",
        {
            "id": "139264",
            "history": [
                {
                    "content": "HHL1P3",
                    "createdBy": "Job",
                    "createdDate": "2022-01-01T00:00:00",
                    "expiryProvisions": "Khoản 2, Điều 35",
                }
            ],
        },
    )
    store.write_json(
        store.docs / "175027.json",
        {
            "id": "175027",
            "docNum": "41/2024/QH15",
            "title": "Luật Bảo hiểm xã hội",
            "docType": {"name": "Luật"},
            "effStatus": {"code": "HHL"},
            "effFrom": "2025-07-01T00:00:00",
            "effTo": "2026-01-01T00:00:00",
            "documentContent": {"content": "<p>không có điều nào</p>"},
        },
    )
    store.write_jsonl(
        store.edges,
        [
            {"source": "152668", "target": "139264", "code": 9, "seen_on": "139264"},
            # Luật Nhà giáo 73/2025 sửa đổi một số điều của Bộ luật Lao động, giải thích được HHL1P
            {"source": "179262", "target": "139264", "code": 10, "seen_on": "139264"},
            {"source": "179273", "target": "175027", "code": 12, "seen_on": "175027"},
        ],
    )
    return store


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_knowledge_writes_all_four_outputs(tmp_path, capsys):
    store = seed(tmp_path)
    out = tmp_path / "processed"
    assert main(["--raw-dir", str(store.root), "--out-dir", str(out), "--today", "2026-09-14"]) == 0

    relations = read(out / "relations.jsonl")
    assert {(r["source_doc_id"], r["reference_type"]) for r in relations} == {
        ("152668", 9),
        ("179262", 10),
        ("179273", 12),
    }

    statuses = read(out / "article_status.jsonl")
    from_history = [s for s in statuses if s["source"] == "history"]
    assert from_history[0]["article_number"] == "35" and from_history[0]["clause_number"] == "2"

    definitions = read(out / "definitions.jsonl")
    assert [d["term"] for d in definitions] == ["Người lao động"]
    assert definitions[0]["doc_id"] == "139264"

    conflicts = (out / "validity_conflicts.txt").read_text(encoding="utf-8")
    assert "175027" in conflicts and "nghi nhập sai loại quan hệ" in conflicts
    assert "139264" not in conflicts
    assert "văn bản có mâu thuẫn hiệu lực: 1" in capsys.readouterr().out


def test_knowledge_can_limit_to_given_ids(tmp_path):
    store = seed(tmp_path)
    out = tmp_path / "processed"
    main(["--raw-dir", str(store.root), "--out-dir", str(out), "--doc-ids", "139264"])
    assert (out / "validity_conflicts.txt").read_text(encoding="utf-8") == ""
