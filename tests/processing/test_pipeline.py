"""Test lệnh xử lý offline: đọc data/raw, ghi chunks.jsonl và báo cáo parser."""

from __future__ import annotations

import json
from pathlib import Path

from lawrag.processing.chunker import chunk_document
from lawrag.processing.generated_metadata import source_hash
from lawrag.processing.parser import parse_document
from lawrag.processing.pipeline import main
from lawrag.schemas import Chunk
from lawrag.storage.raw import RawStore

FIXTURES = Path(__file__).parent / "fixtures"


def seed_raw(tmp_path: Path) -> RawStore:
    store = RawStore(tmp_path / "raw")
    store.ensure()
    for doc_id, fixture in (("139264", "modern_law.html"), ("9999", "legacy_doc.html")):
        store.write_json(
            store.docs / f"{doc_id}.json",
            {
                "id": doc_id,
                "docNum": f"{doc_id}/2019/QH14",
                "title": "Văn bản thử",
                "effStatus": {"code": "CHL"},
                "documentContent": {"content": (FIXTURES / fixture).read_text(encoding="utf-8")},
            },
        )
    return store


def test_process_writes_chunks_and_reports(tmp_path, capsys):
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    assert main(["--raw-dir", str(store.root), "--out-dir", str(out)]) == 0

    chunks = [
        json.loads(line) for line in (out / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert {c["doc_id"] for c in chunks} == {"139264", "9999"}
    assert chunks[0]["metadata"]["eff_status_code"] == "CHL"

    reports = {r["doc_id"]: r for r in RawStore.read_jsonl(out / "parser_report.jsonl")}
    assert reports["139264"]["articles"] == 3 and reports["139264"]["used_fallback"] is False
    assert reports["9999"]["used_fallback"] is True

    issues = (out / "parser_issues.txt").read_text(encoding="utf-8")
    assert "9999" in issues and "nhảy cóc" in issues  # Điều 1 -> Điều 3
    assert "dùng parser dự phòng (HTML cũ): 1" in capsys.readouterr().out


def test_process_can_limit_to_given_ids(tmp_path):
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    main(["--raw-dir", str(store.root), "--out-dir", str(out), "--doc-ids", "139264"])
    chunks = [
        json.loads(line) for line in (out / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert {c["doc_id"] for c in chunks} == {"139264"}


def test_process_applies_generated_metadata_to_article_and_clause_chunks(tmp_path, capsys):
    store = RawStore(tmp_path / "raw")
    store.ensure()
    doc = {
        "id": "700",
        "docNum": "1/2020/QH15",
        "title": "Luật thử nghiệm",
        "effStatus": {"code": "CHL"},
        "documentContent": {
            "content": (
                '<p class="prov-article">Điều 1.</p>'
                '<p class="prov-clause">1. Người lao động được nghỉ hằng năm theo quy định.</p>'
                '<p class="prov-clause">2. Thời gian nghỉ do hai bên thỏa thuận.</p>'
                '<p class="prov-article">Điều 2. Điều có tiêu đề thật</p>'
                '<p class="prov-clause">1. Nội dung khác.</p>'
            )
        },
    }
    store.write_json(store.docs / "700.json", doc)
    parsed = parse_document(doc)
    untitled, titled = parsed.articles
    cache = tmp_path / "processed" / "generated_article_metadata.jsonl"
    cache.parent.mkdir()
    cache.write_text(
        "\n".join(
            json.dumps(row, ensure_ascii=False)
            for row in (
                {
                    "article_id": "700:1",
                    "source_sha256": source_hash(untitled.text),
                    "generated_title": "Quyền nghỉ hằng năm",
                    "generated_summary": "Người lao động được nghỉ hằng năm theo quy định.",
                },
                {
                    "article_id": "700:2",
                    "source_sha256": source_hash(titled.text),
                    "generated_title": "Không được áp dụng",
                    "generated_summary": "Không được áp dụng cho Điều đã có tiêu đề.",
                },
            )
        )
        + "\n",
        encoding="utf-8",
    )

    assert (
        main(
            [
                "--raw-dir",
                str(store.root),
                "--out-dir",
                str(cache.parent),
                "--max-article-chars",
                "10",
                "--all-docs",
            ]
        )
        == 0
    )
    actual = [
        Chunk.model_validate_json(line)
        for line in (cache.parent / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    expected = chunk_document(parsed, doc, max_article_chars=10)
    expected_by_id = {chunk.chunk_id: chunk for chunk in expected}
    article_chunks = [c for c in actual if c.chunk_id == "700:1" or c.parent_id == "700:1"]
    assert len(article_chunks) >= 2
    assert all(c.metadata.generated_title == "Quyền nghỉ hằng năm" for c in article_chunks)
    assert all(c.metadata.generated_summary for c in article_chunks)
    assert all(c.text == expected_by_id[c.chunk_id].text for c in article_chunks)
    assert all(c.citation == expected_by_id[c.chunk_id].citation for c in article_chunks)
    titled_chunk = next(c for c in actual if c.chunk_id == "700:2" or c.parent_id == "700:2")
    assert titled_chunk.metadata.article_title == "Điều có tiêu đề thật"
    assert titled_chunk.metadata.generated_title is None
    assert "metadata Điều do máy sinh đã áp dụng: 1" in capsys.readouterr().out


def test_process_ghi_quan_he_cau_chu_va_canh_bao(tmp_path, capsys):
    store = seed_raw(tmp_path)
    out = tmp_path / "processed"
    assert main(["--raw-dir", str(store.root), "--out-dir", str(out)]) == 0
    assert (out / "text_relations.jsonl").exists() and (out / "validity_hints.jsonl").exists()
    printed = capsys.readouterr().out
    assert "quan hệ đọc từ câu chữ: " in printed and "cảnh báo hiệu lực (B, C)" in printed


def seed_chain(store: RawStore) -> None:
    """300 bị 301 cho hết hiệu lực bằng câu chữ, nguồn để trống `effTo` của 300."""
    docs = {
        "300": ("2014-01-01", "<p>Điều 1. Phạm vi</p><p>Nội dung cũ.</p>"),
        "301": (
            "2020-01-01",
            "<p>Điều 1. Hiệu lực thi hành</p><p>Nghị định số 300/2014/NĐ-CP ngày 01 tháng 01 năm "
            "2014 của Chính phủ hết hiệu lực kể từ ngày Nghị định này có hiệu lực.</p>",
        ),
    }
    for doc_id, (day, html) in docs.items():
        store.write_json(
            store.docs / f"{doc_id}.json",
            {
                "id": doc_id,
                "docNum": f"{doc_id}/{day[:4]}/NĐ-CP",
                "title": f"Nghị định {doc_id}",
                "docType": {"name": "Nghị định"},
                "effStatus": {"code": "CHL"},
                "issueDate": f"{day}T00:00:00",
                "effFrom": f"{day}T00:00:00",
                "documentContent": {"content": html},
            },
        )


def test_process_ghi_ngay_het_hieu_luc_suy_ra_vao_chunk(tmp_path, capsys):
    store = RawStore(tmp_path / "raw")
    store.ensure()
    seed_chain(store)
    out = tmp_path / "processed"
    assert main(["--raw-dir", str(store.root), "--out-dir", str(out), "--all-docs"]) == 0

    chunks = [Chunk.model_validate_json(line) for line in (out / "chunks.jsonl").open()]
    old = [c.metadata for c in chunks if c.doc_id == "300"]
    assert old and all(m.eff_to is None for m in old)  # ngày của nguồn giữ nguyên
    assert {(str(m.eff_to_inferred), m.eff_to_inferred_by) for m in old} == {("2020-01-01", "301")}
    assert all(c.metadata.eff_to_inferred is None for c in chunks if c.doc_id == "301")
    assert "văn bản đã chết suy được ngày hết hiệu lực: 1" in capsys.readouterr().out
