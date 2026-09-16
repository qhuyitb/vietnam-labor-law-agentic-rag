"""Nạp kho vào cơ sở dữ liệu, chạy trên SQLite trong file tạm nên không cần PostgreSQL."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from tests.processing.test_knowledge import seed

from lawrag.processing.chunker import chunk_document
from lawrag.processing.knowledge import main as knowledge_main
from lawrag.processing.loader import ensure_schema, load_corpus, main
from lawrag.processing.parser import parse_document
from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Base,
    Clause,
    Definition,
    DocRelation,
    Document,
    Snapshot,
)
from lawrag.storage.raw import RawStore


@pytest.fixture
def corpus(tmp_path: Path) -> tuple[RawStore, Path]:
    store = seed(tmp_path)
    processed = tmp_path / "processed"
    knowledge_main(
        ["--raw-dir", str(store.root), "--out-dir", str(processed), "--today", "2026-09-14"]
    )
    return store, processed


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    url = f"sqlite:///{tmp_path / 'lawrag.sqlite'}"
    Base.metadata.create_all(create_engine(url))
    return url


def _load(url: str, store: RawStore, processed: Path, **kw) -> dict[str, int]:
    return load_corpus(
        create_engine(url),
        store,
        processed,
        snapshot_date="2026-09-14",
        today=date(2026, 9, 14),
        **kw,
    )


def test_nap_du_bay_bang(corpus, db_url) -> None:
    store, processed = corpus
    counts = _load(db_url, store, processed)
    assert counts == {
        "documents": 2,
        "articles": 1,
        "clauses": 1,
        "doc_relations": 3,
        "article_status": counts["article_status"],
        "definitions": 1,
    }
    assert counts["article_status"] >= 1

    from sqlalchemy.orm import Session

    with Session(create_engine(db_url)) as s:
        snap = s.get(Snapshot, date(2026, 9, 14))
        assert snap is not None and snap.document_count == 2

        bllđ = s.get(Document, "139264")
        assert bllđ.eff_status_code == "HHL1P" and bllđ.eff_status_name
        assert bllđ.fields is None and bllđ.public_date is None  # kho mẫu không có trường thêm
        assert bllđ.validity_conflict is False

        bhxh = s.get(Document, "175027")
        assert bhxh.validity_conflict is True and "nghi nhập sai" in bhxh.validity_conflict_note

        definition = s.scalars(select(Definition)).one()
        assert definition.article_id == "139264:3"
        status = s.scalars(select(ArticleStatus).where(ArticleStatus.source == "history")).first()
        assert status.article_id == "139264:35"


def test_id_dieu_khoan_khop_voi_chunk_id(corpus, db_url) -> None:
    """Tool đọc chunk_id từ Qdrant rồi tra sang bảng articles/clauses phải trúng."""
    store, processed = corpus
    _load(db_url, store, processed)
    doc = store.read_json(store.docs / "139264.json")
    chunk_ids = {c.chunk_id for c in chunk_document(parse_document(doc), doc)}

    from sqlalchemy.orm import Session

    with Session(create_engine(db_url)) as s:
        article_ids = set(s.scalars(select(Article.article_id)))
        clause_ids = set(s.scalars(select(Clause.clause_id)))
    assert chunk_ids <= article_ids | clause_ids
    assert "139264:3" in article_ids and "139264:3:1" in clause_ids


def test_nap_lai_khong_sinh_ban_trung(corpus, db_url) -> None:
    store, processed = corpus
    first = _load(db_url, store, processed)
    second = _load(db_url, store, processed)
    assert first == second

    from sqlalchemy.orm import Session

    with Session(create_engine(db_url)) as s:
        assert s.scalar(select(func.count()).select_from(Document)) == 2
        assert s.scalar(select(func.count()).select_from(Article)) == 1
        assert s.scalar(select(func.count()).select_from(DocRelation)) == 3
        assert s.scalar(select(func.count()).select_from(Definition)) == 1


def test_nap_mot_van_ban_giu_nguyen_phan_con_lai(corpus, db_url) -> None:
    """--doc-ids chỉ thay phần thuộc văn bản đó; quan hệ và văn bản khác không bị xóa."""
    store, processed = corpus
    _load(db_url, store, processed)
    counts = _load(db_url, store, processed, doc_ids={"139264"})
    assert counts["documents"] == 1 and counts["doc_relations"] == 0

    from sqlalchemy.orm import Session

    with Session(create_engine(db_url)) as s:
        assert s.get(Document, "175027") is not None
        assert s.scalar(select(func.count()).select_from(DocRelation)) == 3
        assert s.scalar(select(func.count()).select_from(Definition)) == 1


def test_thieu_bang_thi_bao_chay_migrate(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="make migrate"):
        ensure_schema(create_engine(f"sqlite:///{tmp_path / 'empty.sqlite'}"))


def test_cli_chay_duoc_va_in_so_dong(corpus, db_url, capsys) -> None:
    store, processed = corpus
    assert (
        main(
            [
                "--raw-dir",
                str(store.root),
                "--processed-dir",
                str(processed),
                "--dsn",
                db_url,
                "--today",
                "2026-09-14",
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "documents: 2" in out and "definitions: 1" in out


def test_cli_bao_khi_chua_chay_knowledge(tmp_path: Path, db_url) -> None:
    store = seed(tmp_path)
    with pytest.raises(SystemExit, match="make knowledge"):
        main(
            ["--raw-dir", str(store.root), "--processed-dir", str(tmp_path / "x"), "--dsn", db_url]
        )
