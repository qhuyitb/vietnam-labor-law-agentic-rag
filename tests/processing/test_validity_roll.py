"""Roll nhãn hiệu lực cấp văn bản theo ngày thật (deviation #94): quy tắc, ghi hai chỗ, idempotent."""

from __future__ import annotations

import threading
from datetime import date, datetime

import pytest
from qdrant_client import QdrantClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from tests.retrieval.fakes import FakeEmbedder, make_chunk

from lawrag.processing.indexer import index_chunks
from lawrag.processing.validity_roll import (
    VN_TZ,
    main,
    roll_in_background,
    roll_validity,
    rolled_effect,
    seconds_until_next_run,
    vn_today,
)
from lawrag.storage.models import Base, Document

TODAY = date(2026, 12, 20)
COLLECTION = "test_roll"


@pytest.mark.parametrize(
    ("effect", "eff_from", "eff_to", "expected"),
    [
        ("not_yet_in_force", date(2026, 12, 12), None, "in_force"),
        ("not_yet_in_force", TODAY, None, "in_force"),  # đúng ngày có hiệu lực là đã sống
        ("not_yet_in_force", date(2026, 12, 21), None, "not_yet_in_force"),
        ("not_yet_in_force", None, None, "not_yet_in_force"),
        ("not_yet_in_force", date(2026, 1, 1), date(2026, 6, 1), "expired_total"),
        ("in_force", date(2020, 1, 1), TODAY, "expired_total"),  # hết đúng ngày, như valid_on
        ("in_force", date(2020, 1, 1), date(2026, 12, 21), "in_force"),
        ("in_force", date(2020, 1, 1), None, "in_force"),
        ("expired_partial", None, date(2026, 12, 1), "expired_total"),
        ("expired_partial", None, None, "expired_partial"),
        ("expired_total", None, date(2030, 1, 1), "expired_total"),
        ("suspended", date(2020, 1, 1), date(2026, 1, 1), "suspended"),
        ("obsolete", date(2020, 1, 1), date(2026, 1, 1), "obsolete"),
        (None, date(2020, 1, 1), date(2026, 1, 1), None),
    ],
)
def test_quy_tac_roll(
    effect: str | None, eff_from: date | None, eff_to: date | None, expected: str | None
) -> None:
    assert rolled_effect(effect, eff_from, eff_to, TODAY) == expected


def test_ngay_theo_gio_viet_nam() -> None:
    # 17:30 UTC ngày 19 là 00:30 ngày 20 ở Việt Nam
    assert vn_today(datetime.fromisoformat("2026-12-19T17:30:00+00:00")) == TODAY


def test_lan_chay_ke_tiep_luc_00_01_gio_viet_nam() -> None:
    assert seconds_until_next_run(datetime(2026, 12, 20, 0, 0, tzinfo=VN_TZ)) == 60
    assert seconds_until_next_run(datetime(2026, 12, 20, 0, 1, tzinfo=VN_TZ)) == 24 * 3600
    assert seconds_until_next_run(datetime(2026, 12, 20, 23, 0, tzinfo=VN_TZ)) == 3660
    # Thức sớm trước nửa đêm thì lượt kế tiếp ngay sau 00:01, không lỡ cả một ngày
    assert seconds_until_next_run(datetime(2026, 12, 19, 23, 59, 59, tzinfo=VN_TZ)) == 61


DOCS = [
    # doc_id, số hiệu, mã gốc, nhãn gốc, eff_from, eff_to
    ("177", "177/2026/TT-BQP", "CCHL", "not_yet_in_force", date(2026, 12, 12), None),
    ("17", "17/2025/TT-BNV", "CHL", "in_force", date(2025, 7, 1), date(2026, 10, 1)),
    ("45", "45/2019/QH14", "CHL", "in_force", date(2021, 1, 1), None),
    ("99", "99/2027/NĐ-CP", "CCHL", "not_yet_in_force", date(2027, 1, 1), None),
    ("12", "12/2020/TT", "HHL1P3", "expired_partial", None, date(2026, 11, 1)),
    ("1", "1/2010/TT", "TNHL", "suspended", None, date(2020, 1, 1)),
]


def _engine() -> Engine:
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        for doc_id, num, code, effect, eff_from, eff_to in DOCS:
            session.add(
                Document(
                    doc_id=doc_id,
                    doc_num=num,
                    title=num,
                    eff_status_code=code,
                    eff_status_name="tên gốc",
                    eff_effect=effect,
                    eff_from=eff_from,
                    eff_to=eff_to,
                )
            )
    return engine


def _client() -> QdrantClient:
    client = QdrantClient(":memory:")
    chunks = [
        make_chunk(doc_id, article, "nội dung", eff_effect=effect)
        for doc_id, _, _, effect, _, _ in DOCS
        for article in ("1", "2")
    ]
    index_chunks(client, COLLECTION, FakeEmbedder(), chunks)
    return client


def _pg(engine: Engine) -> dict[str, tuple[str | None, str | None, str | None]]:
    with Session(engine) as session:
        return {
            d.doc_id: (d.eff_effect, d.eff_status_name, d.eff_status_code)
            for d in session.scalars(select(Document))
        }


def _qdrant(client: QdrantClient) -> dict[str, set[str]]:
    points, _ = client.scroll(COLLECTION, limit=100, with_payload=True)
    labels: dict[str, set[str]] = {}
    for point in points:
        payload = point.payload or {}
        labels.setdefault(payload["doc_id"], set()).add(payload["eff_effect"])
    return labels


EXPECTED = {
    "177": "in_force",
    "17": "expired_total",
    "45": "in_force",
    "99": "not_yet_in_force",
    "12": "expired_total",
    "1": "suspended",
}


def test_ghi_ca_postgresql_lan_qdrant_va_giu_ma_goc() -> None:
    engine, client = _engine(), _client()
    rolls = roll_validity(engine, client, COLLECTION, today=TODAY)

    assert sorted(r.doc_id for r in rolls if r.pending) == ["12", "17", "177"]
    pg = _pg(engine)
    assert {doc_id: row[0] for doc_id, row in pg.items()} == EXPECTED
    assert pg["177"] == ("in_force", "Còn hiệu lực", "CCHL")
    assert pg["17"] == ("expired_total", "Hết hiệu lực toàn bộ", "CHL")
    assert pg["45"][1] == "tên gốc"  # văn bản không đổi nhãn thì không đụng
    assert _qdrant(client) == {doc_id: {label} for doc_id, label in EXPECTED.items()}


def test_chay_lai_khong_doi_gi_them() -> None:
    engine, client = _engine(), _client()
    roll_validity(engine, client, COLLECTION, today=TODAY)
    again = roll_validity(engine, client, COLLECTION, today=TODAY)
    assert [r for r in again if r.pending] == []
    assert {doc_id: row[0] for doc_id, row in _pg(engine).items()} == EXPECTED


def test_qdrant_bi_ghi_lai_nhan_goc_thi_luot_sau_sua_not() -> None:
    """Một lượt index-sync riêng lẻ ghi lại nhãn gốc vào Qdrant trong khi PostgreSQL đã roll."""
    engine, client = _engine(), _client()
    roll_validity(engine, client, COLLECTION, today=TODAY)
    index_chunks(
        client,
        COLLECTION,
        FakeEmbedder(),
        [make_chunk("177", "1", "nội dung", eff_effect="not_yet_in_force")],
    )
    roll_validity(engine, client, COLLECTION, today=TODAY)
    assert _qdrant(client)["177"] == {"in_force"}


def test_dry_run_khong_ghi() -> None:
    engine, client = _engine(), _client()
    rolls = roll_validity(engine, client, COLLECTION, today=TODAY, apply=False)
    assert len([r for r in rolls if r.pending]) == 3
    assert _pg(engine)["177"][0] == "not_yet_in_force"
    assert _qdrant(client)["177"] == {"not_yet_in_force"}


def test_lenh_dry_run_in_so_hieu(tmp_path, capsys) -> None:
    dsn = f"sqlite:///{tmp_path / 'kb.sqlite'}"
    engine = create_engine(dsn)
    Base.metadata.create_all(engine)
    with Session(engine) as session, session.begin():
        session.add(
            Document(
                doc_id="177",
                doc_num="177/2026/TT-BQP",
                title="x",
                eff_status_code="CCHL",
                eff_effect="not_yet_in_force",
                eff_from=date(2026, 12, 12),
            )
        )
    assert main(["--dsn", dsn, "--today", "2026-12-20", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "not_yet_in_force -> in_force: 1" in out
    assert "177/2026/TT-BQP" in out
    assert _pg(engine)["177"][0] == "not_yet_in_force"


def test_chay_nen_loi_chi_log_va_dung_khi_stop(caplog) -> None:
    def broken() -> QdrantClient:
        raise ConnectionError("qdrant down")

    stop = threading.Event()
    thread = roll_in_background(_engine(), broken, COLLECTION, stop=stop)
    stop.set()
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert "roll nhãn hiệu lực lỗi" in caplog.text
