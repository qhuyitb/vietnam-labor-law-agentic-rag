"""`/admin/escalations` và `/admin/corpus-status`: mật khẩu, lọc, phân trang, CSV, số liệu kho."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime

from sqlalchemy.orm import Session
from tests.api.helpers import make_client

from lawrag.storage.models import Article, Document, Escalation, Snapshot

PASSWORD = "demo-pass-2026"
AUTH = {"Authorization": f"Bearer {PASSWORD}"}


def seed_escalations(engine) -> None:
    trace = json.dumps([{"name": "search_legal", "args": {"query": "q"}}])
    with Session(engine) as db:
        db.add_all(
            [
                Escalation(
                    question='=HYPERLINK("http://x")',
                    reason="out_of_scope",
                    created_at=datetime(2026, 11, 1, 8),
                ),
                Escalation(
                    question="Lương tối thiểu vùng V?",
                    reason="retrieval_miss",
                    tool_trace=trace,
                    retrieved_context="[]",
                    created_at=datetime(2026, 11, 1, 9),
                ),
                Escalation(
                    question="Nghị định 999/2026?",
                    reason="missing_document",
                    missing_doc_ref="999/2026/NĐ-CP",
                    created_at=datetime(2026, 11, 1, 10),
                ),
            ]
        )
        db.commit()


def test_chua_dat_mat_khau_thi_khoa_trang_quan_tri() -> None:
    client, _ = make_client([])
    r = client.get("/admin/escalations", headers={"Authorization": "Bearer "})
    assert r.status_code == 503 and "ADMIN_PASSWORD" in r.json()["detail"]


def test_sai_hoac_thieu_mat_khau_thi_401() -> None:
    client, _ = make_client([], admin_password=PASSWORD)
    assert client.get("/admin/corpus-status").status_code == 401
    r = client.get("/admin/corpus-status", headers={"Authorization": "Bearer sai"})
    assert r.status_code == 401
    r = client.get("/admin/corpus-status", headers={"Authorization": f"Basic {PASSWORD}"})
    assert r.status_code == 401


def test_hang_doi_moi_nhat_truoc_loc_theo_ly_do_va_phan_trang() -> None:
    client, engine = make_client([], admin_password=PASSWORD)
    seed_escalations(engine)
    body = client.get("/admin/escalations", headers=AUTH).json()
    assert body["total"] == 3
    assert [i["reason"] for i in body["items"]] == [
        "missing_document",
        "retrieval_miss",
        "out_of_scope",
    ]
    assert body["items"][1]["tool_trace"][0]["name"] == "search_legal"
    page = client.get("/admin/escalations?page=2&page_size=2", headers=AUTH).json()
    assert page["total"] == 3 and [i["reason"] for i in page["items"]] == ["out_of_scope"]
    only = client.get("/admin/escalations?reason=retrieval_miss", headers=AUTH).json()
    assert only["total"] == 1 and only["items"][0]["question"] == "Lương tối thiểu vùng V?"
    assert client.get("/admin/escalations?reason=khac", headers=AUTH).status_code == 422


def test_xuat_csv_co_bom_va_vo_hieu_cong_thuc() -> None:
    client, engine = make_client([], admin_password=PASSWORD)
    seed_escalations(engine)
    r = client.get("/admin/escalations?format=csv&reason=out_of_scope", headers=AUTH)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "escalations.csv" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("﻿"))))
    assert len(rows) == 1 and rows[0]["question"] == '\'=HYPERLINK("http://x")'


def test_trang_thai_kho() -> None:
    client, engine = make_client([], admin_password=PASSWORD, count_chunks=lambda: 32729)
    with Session(engine) as db:
        db.add_all(
            [Snapshot(snapshot_date=date(2026, 9, 1)), Snapshot(snapshot_date=date(2026, 10, 1))]
        )
        db.add_all(
            [
                Document(doc_id="1", title="Bộ luật Lao động", validity_conflict=True),
                Document(doc_id="2", title="Nghị định 145"),
            ]
        )
        db.add(Article(article_id="1:1", doc_id="1", text="Điều 1."))
        db.commit()
    body = client.get("/admin/corpus-status", headers=AUTH).json()
    assert body == {
        "snapshot_date": "2026-10-01",
        "documents": 2,
        "articles": 1,
        "chunks": 32729,
        "validity_conflicts": 1,
    }


def test_khong_dem_duoc_qdrant_thi_chunks_la_null() -> None:
    client, _ = make_client([], admin_password=PASSWORD, count_chunks=lambda: None)
    body = client.get("/admin/corpus-status", headers=AUTH).json()
    assert body["chunks"] is None and body["documents"] == 0 and body["snapshot_date"] is None
