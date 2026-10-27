"""Test lệnh nạp kho tri thức vào PostgreSQL, chạy trên SQLite file nên không cần Docker."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session

from lawrag.processing.chunker import chunk_document
from lawrag.processing.generated_metadata import source_hash
from lawrag.processing.loader import build_rows, check_lengths, load, load_corpus, main
from lawrag.processing.parser import parse_document
from lawrag.processing.scope import ScopeDecision
from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Base,
    Clause,
    Definition,
    DocRelation,
    Document,
    ExternalDocument,
    QueryLog,
    Snapshot,
)
from lawrag.storage.raw import RawStore

LABOR_CODE_HTML = (
    '<p class="prov-chapter">Chương I. NHỮNG QUY ĐỊNH CHUNG</p>'
    '<p class="prov-article">Điều 3. Giải thích từ ngữ</p>'
    '<p class="prov-clause">1. Người lao động là người làm việc cho người sử dụng lao động.</p>'
    '<p class="prov-chapter">Chương III. HỢP ĐỒNG LAO ĐỘNG</p>'
    '<p class="prov-article">Điều 35. Quyền đơn phương chấm dứt hợp đồng lao động</p>'
    '<p class="prov-clause">1. Người lao động có quyền đơn phương chấm dứt hợp đồng.</p>'
    '<p class="prov-clause">2. Người lao động không cần báo trước trong các trường hợp sau.</p>'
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
            "docType": {"name": "Bộ luật"},
            "docGroup": "VBQPPL",
            "agencyName": "Quốc hội",
            "effStatus": {"code": "HHL1P"},
            "issueDate": "2019-11-20T00:00:00",
            "effFrom": "2021-01-01T00:00:00",
            "isConsolidatedDocument": False,
            "documentContent": {"content": LABOR_CODE_HTML},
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
    # Luật BHXH 41/2024 bị nguồn ghi hết hiệu lực toàn bộ: ca mâu thuẫn thật đã gặp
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
            {"source": "179262", "target": "139264", "code": 10, "seen_on": "139264"},
            {"source": "179273", "target": "175027", "code": 12, "seen_on": "175027"},
        ],
    )
    store.write_jsonl(
        store.discovered,
        [
            {"id": "139264", "origin": "seed", "via_code": None, "from_id": None},
            {"id": "175027", "origin": "relation", "via_code": 12, "from_id": "179273"},
        ],
    )
    store.write_jsonl(store.manifest, [{"id": "139264", "snapshot_date": "2026-09-14"}])
    # diagram cho tên văn bản ngoài kho; 139264 có trong kho nên không vào external_documents
    store.write_json(
        store.diagrams / "139264.json",
        {
            "documentNamesBySource": {
                "10": [{"id": "179262", "name": "Luật số 28/2018/QH14 sửa đổi 11 luật"}],
                "9": [{"id": "152668", "name": "Nghị định số 145/2020/NĐ-CP"}],
            },
            "documentNamesByType": {"3": [{"id": "139264", "name": "Bộ luật Lao động"}]},
        },
    )
    return store


@pytest.fixture
def db(tmp_path) -> tuple[str, Engine]:
    """SQLite file có bật khóa ngoại, để bắt lỗi thứ tự xóa/chèn giống PostgreSQL."""
    dsn = f"sqlite:///{tmp_path / 'kb.sqlite'}"
    engine = create_engine(dsn)

    @event.listens_for(engine, "connect")
    def _fk_on(conn, _record):
        conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return dsn, engine


def run(store: RawStore, dsn: str) -> int:
    return main(["--raw-dir", str(store.root), "--dsn", dsn, "--today", "2026-09-14"])


def test_loads_all_knowledge_tables(tmp_path, db, capsys):
    dsn, engine = db
    store = seed(tmp_path)
    assert run(store, dsn) == 0

    with Session(engine) as s:
        docs = {d.doc_id: d for d in s.scalars(select(Document))}
        assert set(docs) == {"139264", "175027"}
        blld = docs["139264"]
        assert blld.doc_num == "45/2019/QH14"
        assert blld.doc_type == "Bộ luật"
        assert blld.doc_group == "VBQPPL"
        assert blld.eff_effect == "expired_partial"
        assert blld.origin == "seed"
        assert blld.snapshot_date.isoformat() == "2026-09-14"
        assert docs["175027"].origin_via_code == 12
        assert docs["175027"].validity_conflict is False
        assert docs["175027"].validity_conflict_note is None
        # cạnh mã 12 tới văn bản không có trong kho: chỉ gắn cờ, không suy "bị thay thế"
        assert docs["175027"].superseded_by_doc_id is None
        assert blld.superseded_by_doc_id is None

        assert {a.article_id for a in s.scalars(select(Article))} == {"139264:3", "139264:35"}
        art35 = s.get(Article, "139264:35")
        assert art35.chapter_title and "Chương III" in art35.chapter_title
        assert art35.context_string.startswith("Bộ luật Lao động > ")

        clauses = {c.clause_id: c for c in s.scalars(select(Clause))}
        # HHL1P3 kèm "Khoản 2, Điều 35": chính khoản 2 đã hết hiệu lực
        assert clauses["139264:35:2"].eff_effect == "expired_total"
        assert clauses["139264:35:1"].eff_effect is None  # bãi bỏ khoản 2 không chạm khoản 1

        # Sự kiện suy từ cạnh sửa đổi không biết Điều nào nên article_id để trống
        statuses = s.scalars(select(ArticleStatus)).all()
        assert [x.article_id for x in statuses if x.article_id] == ["139264:35"]
        assert any(x.source != "history" and x.article_id is None for x in statuses)

        assert s.scalars(select(DocRelation)).all()
        externals = {e.doc_id: e for e in s.scalars(select(ExternalDocument))}
        assert set(externals) == {"152668", "179262"}
        assert externals["179262"].doc_num == "28/2018/QH14"
        definition = s.scalars(select(Definition)).one()
        assert definition.article_id == "139264:3"

        # snapshot của manifest cho 139264, của config cho văn bản không có dòng manifest
        assert {x.snapshot_date.isoformat() for x in s.scalars(select(Snapshot))} >= {"2026-09-14"}

    out = capsys.readouterr().out
    assert "documents: 2" in out
    assert "văn bản có mâu thuẫn hiệu lực: 0" in out


def test_article_and_clause_ids_match_qdrant_chunk_ids(tmp_path):
    store = seed(tmp_path)
    rows = build_rows(store, snapshot_date=None)
    doc = store.read_json(store.docs / "139264.json")
    chunks = chunk_document(parse_document(doc), doc, max_article_chars=10)

    db_ids = {r["article_id"] for r in rows.articles} | {r["clause_id"] for r in rows.clauses}
    for chunk in chunks:
        assert chunk.chunk_id in db_ids
        if chunk.parent_id:
            assert chunk.parent_id in db_ids


def test_build_rows_uses_explicit_generated_metadata_cache(tmp_path):
    store = seed(tmp_path)
    doc_path = store.docs / "139264.json"
    doc = store.read_json(doc_path)
    doc["documentContent"]["content"] = doc["documentContent"]["content"].replace(
        "Điều 3. Giải thích từ ngữ", "Điều 3."
    )
    store.write_json(doc_path, doc)
    article = next(a for a in parse_document(doc).articles if a.number == "3")
    cache = tmp_path / "metadata.jsonl"
    cache.write_text(
        json.dumps(
            {
                "article_id": "139264:3",
                "source_sha256": source_hash(article.text),
                "generated_title": "Khái niệm người lao động",
                "generated_summary": "Điều giải thích khái niệm người lao động.",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    rows = build_rows(store, snapshot_date=None, generated_metadata_path=cache)

    generated_article = next(row for row in rows.articles if row["article_id"] == "139264:3")
    assert generated_article["generated_title"] == "Khái niệm người lao động"
    assert generated_article["generated_summary"] == "Điều giải thích khái niệm người lao động."


def test_rerun_replaces_content_and_keeps_operational_tables(tmp_path, db):
    dsn, engine = db
    store = seed(tmp_path)
    assert run(store, dsn) == 0
    with Session(engine) as s, s.begin():
        s.add(QueryLog(question="Nghỉ việc có cần báo trước?", outcome="answered"))

    (store.docs / "175027.json").unlink()  # văn bản bị loại khỏi kho
    assert run(store, dsn) == 0
    assert run(store, dsn) == 0  # chạy lại lần nữa không sinh bản trùng

    with Session(engine) as s:
        assert [d.doc_id for d in s.scalars(select(Document))] == ["139264"]
        assert len(s.scalars(select(Article)).all()) == 2
        assert len(s.scalars(select(Definition)).all()) == 1
        assert len(s.scalars(select(QueryLog)).all()) == 1


def test_doc_ids_replaces_only_those_documents(tmp_path, db, capsys):
    dsn, engine = db
    store = seed(tmp_path)
    assert run(store, dsn) == 0

    # Sửa tiêu đề Điều 35 của BLLĐ trong raw, rồi chỉ nạp lại văn bản này
    doc = store.read_json(store.docs / "139264.json")
    doc["documentContent"]["content"] = doc["documentContent"]["content"].replace(
        "Quyền đơn phương", "Quyền đơn phương (đã sửa)"
    )
    store.write_json(store.docs / "139264.json", doc)
    args = ["--raw-dir", str(store.root), "--dsn", dsn, "--today", "2026-09-14"]
    assert main([*args, "--doc-ids", "139264"]) == 0

    with Session(engine) as s:
        assert "(đã sửa)" in s.get(Article, "139264:35").title
        assert s.get(Document, "175027") is not None  # văn bản ngoài phạm vi giữ nguyên
        assert len(s.scalars(select(DocRelation)).all()) == 2  # cạnh thay thế sai đã bị loại
        assert len(s.scalars(select(ExternalDocument)).all()) == 2  # bảng của cả đồ thị, giữ nguyên
        assert len(s.scalars(select(Article)).all()) == 2
        counts = {
            x.snapshot_date.isoformat(): x.document_count for x in s.scalars(select(Snapshot))
        }
        assert sum(counts.values()) == 2  # đếm cả kho, không chỉ lượt nạp một phần
    assert "nạp một phần: 1 văn bản" in capsys.readouterr().out


def test_doc_ids_removes_document_gone_from_raw(tmp_path, db, capsys):
    dsn, engine = db
    store = seed(tmp_path)
    assert run(store, dsn) == 0
    (store.docs / "139264.json").unlink()
    args = ["--raw-dir", str(store.root), "--dsn", dsn, "--today", "2026-09-14"]
    assert main([*args, "--doc-ids", "139264"]) == 0

    with Session(engine) as s:
        assert [d.doc_id for d in s.scalars(select(Document))] == ["175027"]
        assert s.scalars(select(Article)).all() == []
        assert s.scalars(select(Definition)).all() == []
    assert "139264: không có trong" in capsys.readouterr().out


def test_load_order_respects_foreign_keys(tmp_path, db):
    # Engine của fixture bật PRAGMA foreign_keys, main() thì không, nên gọi load() trực tiếp
    _, engine = db
    rows = build_rows(seed(tmp_path), snapshot_date=None)
    for _ in range(2):
        with Session(engine) as s, s.begin():
            load(s, rows)
    with Session(engine) as s:
        assert len(s.scalars(select(Clause)).all()) == len(rows.clauses)


def test_duplicate_article_number_is_kept_with_the_same_key_as_the_chunk(tmp_path, db):
    store = seed(tmp_path)
    doc = store.read_json(store.docs / "139264.json")
    doc["documentContent"]["content"] += (
        '<p class="prov-article">Điều 35. Điều bị lặp số</p><p>Nội dung lặp.</p>'
    )
    store.write_json(store.docs / "139264.json", doc)

    rows = build_rows(store, snapshot_date=None)
    ids = [r["article_id"] for r in rows.articles]
    assert ids.count("139264:35") == 1
    dup = next(i for i in ids if i.startswith("139264:35@"))

    # Khóa phải trùng chunk_id mà chunker sinh cho cùng Điều
    parsed = parse_document(store.read_json(store.docs / "139264.json"))
    chunk_ids = {
        c.chunk_id for c in chunk_document(parsed, store.read_json(store.docs / "139264.json"))
    }
    assert dup in chunk_ids

    # Nạp thật vào bảng: hai Điều cùng số trong một văn bản không được vỡ ràng buộc nào
    dsn, engine = db
    assert run(store, dsn) == 0
    with Session(engine) as s:
        numbers = s.scalars(select(Article.number).where(Article.doc_id == "139264")).all()
    assert numbers.count("35") == 2


def test_out_of_scope_documents_are_not_loaded(tmp_path):
    store = seed(tmp_path)
    scope = {"175027": ScopeDecision(doc_id="175027", keep=False, rule="local")}
    rows = build_rows(store, snapshot_date=None, scope=scope)
    loaded = {d["doc_id"] for d in rows.documents}
    assert "175027" not in loaded and "139264" in loaded
    assert all(a["doc_id"] != "175027" for a in rows.articles)


def test_value_longer_than_column_fails_loudly():
    with pytest.raises(ValueError, match="documents.doc_num"):
        check_lengths(Document, [{"doc_id": "1", "doc_num": "x" * 121}])


def test_load_corpus_is_callable_from_code(tmp_path, db):
    # Test của tools dựng cơ sở dữ liệu mẫu bằng đường này, không qua CLI
    _, engine = db
    rows = load_corpus(engine, seed(tmp_path), snapshot_date="2026-09-14")
    with Session(engine) as s:
        assert len(s.scalars(select(Document)).all()) == len(rows.documents) == 2


def test_missing_tables_asks_for_migrate(tmp_path):
    store = seed(tmp_path)
    with pytest.raises(SystemExit, match="make migrate"):
        main(["--raw-dir", str(store.root), "--dsn", f"sqlite:///{tmp_path / 'empty.sqlite'}"])


def test_missing_raw_docs_stops(tmp_path, db):
    dsn, _ = db
    with pytest.raises(SystemExit):
        main(["--raw-dir", str(tmp_path / "empty"), "--dsn", dsn])


def test_partial_load_still_sees_the_replacer_outside_doc_ids(tmp_path):
    """`--doc-ids X` không kèm văn bản thay thế X vẫn phải ghi `superseded_by_doc_id`, để PostgreSQL
    khớp Qdrant (`make process` tính trên cả kho)."""
    store = seed(tmp_path)
    for doc_id, issued in (("300", "2014-01-01"), ("301", "2020-01-01")):
        store.write_json(
            store.docs / f"{doc_id}.json",
            {
                "id": doc_id,
                "docNum": f"{doc_id}/{issued[:4]}/NĐ-CP",
                "title": f"Nghị định {doc_id}",
                "docType": {"name": "Nghị định"},
                "effStatus": {"code": "CHL"},
                "issueDate": f"{issued}T00:00:00",
                "documentContent": {"content": "<p>không có điều nào</p>"},
            },
        )
    edges = store.read_jsonl(store.edges)
    store.write_jsonl(
        store.edges, [*edges, {"source": "301", "target": "300", "code": 12, "seen_on": "300"}]
    )

    rows = build_rows(store, snapshot_date=None, today=None, doc_ids={"300"})
    [doc] = rows.documents
    assert doc["doc_id"] == "300" and doc["superseded_by_doc_id"] == "301"


def test_cau_chu_cua_van_ban_moi_va_canh_bao_vao_documents(tmp_path):
    """Văn bản 301 nói "Nghị định số 300/... hết hiệu lực" mà nguồn không có cạnh: 300 bị thay
    thế; văn bản 302 hướng dẫn 303 đã hết hiệu lực: có `validity_hint` (deviation #50)."""
    store = seed(tmp_path)
    docs = {
        "300": ("2014-01-01", "CHL", "<p>Điều 1. Phạm vi</p><p>Nội dung cũ.</p>"),
        "301": (
            "2020-01-01",
            "CHL",
            "<p>Điều 1. Hiệu lực thi hành</p><p>Nghị định số 300/2014/NĐ-CP ngày 01 tháng 01 năm "
            "2014 của Chính phủ hết hiệu lực kể từ ngày Nghị định này có hiệu lực.</p>",
        ),
        "302": ("2016-01-01", "CHL", "<p>Điều 1. Hướng dẫn</p><p>Nội dung.</p>"),
        "303": ("2012-01-01", "HHL", "<p>Điều 1. Luật cũ</p><p>Nội dung.</p>"),
    }
    for doc_id, (issued, code, html) in docs.items():
        store.write_json(
            store.docs / f"{doc_id}.json",
            {
                "id": doc_id,
                "docNum": f"{doc_id}/{issued[:4]}/NĐ-CP",
                "title": f"Nghị định {doc_id}",
                "docType": {"name": "Nghị định"},
                "effStatus": {"code": code},
                "issueDate": f"{issued}T00:00:00",
                "documentContent": {"content": html},
            },
        )
    edges = store.read_jsonl(store.edges)
    store.write_jsonl(
        store.edges, [*edges, {"source": "302", "target": "303", "code": 9, "seen_on": "302"}]
    )

    rows = build_rows(store, snapshot_date=None, today=None, doc_ids={"300", "302"})
    by_id = {d["doc_id"]: d for d in rows.documents}
    assert by_id["300"]["superseded_by_doc_id"] == "301"
    assert "hướng dẫn 303/2012/NĐ-CP, nay đã hết hiệu lực" in by_id["302"]["validity_hint"]


def test_documents_ghi_ngay_het_hieu_luc_suy_ra(tmp_path):
    """Cùng cách suy với `make process`, kể cả khi chỉ nạp riêng văn bản bị thay."""
    store = seed(tmp_path)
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

    rows = build_rows(store, snapshot_date=None, today=None, doc_ids={"300"})
    [doc] = rows.documents
    assert doc["eff_to"] is None
    assert (doc["eff_to_inferred"], doc["eff_to_inferred_by"]) == (date(2020, 1, 1), "301")
    assert doc["replaced_directly_by_doc_id"] == "301"
