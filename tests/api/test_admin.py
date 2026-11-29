"""Quyền vào `/admin/*` (AD01, AD02), hàng đợi leo thang và trạng thái dữ liệu (AD06)."""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime

import pytest
from sqlalchemy.orm import Session
from tests.api.helpers import ADMIN_EMAIL, ADMIN_PASSWORD, admin_client, another_client, make_client

from lawrag.api.runtime import QdrantInfo
from lawrag.storage.models import (
    Article,
    Clause,
    DisabledDocument,
    Document,
    Escalation,
    Snapshot,
)

ADMIN_PATHS = [
    "/admin/escalations",
    "/admin/corpus-status",
    "/admin/users",
    "/admin/documents",
    "/admin/stats",
    "/admin/counts",
    "/admin/queries",
]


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
                    resolved=True,
                    created_at=datetime(2026, 11, 1, 10),
                ),
            ]
        )
        db.commit()


# --- AD01, AD02: đăng nhập, đăng xuất quản trị ---


@pytest.mark.parametrize("path", ADMIN_PATHS)
def test_chua_dang_nhap_thi_401_tai_khoan_thuong_thi_403(path) -> None:
    client, _ = make_client([])
    assert client.get(path).status_code == 401
    client.post(
        "/auth/register", json={"email": "user@example.com", "password": "mat-khau-dai-123"}
    )
    r = client.get(path)
    assert r.status_code == 403 and r.json()["detail"] == "cần quyền quản trị"


@pytest.mark.parametrize("path", ADMIN_PATHS)
def test_admin_vao_duoc_moi_trang_quan_tri(path) -> None:
    client, engine = make_client([])
    assert admin_client(client, engine).get(path).status_code == 200


def test_admin_dang_nhap_bang_auth_login_va_thay_vai_tro() -> None:
    client, engine = make_client([])
    admin = admin_client(client, engine)
    me = admin.get("/auth/me").json()
    assert me["email"] == ADMIN_EMAIL and me["role"] == "admin"


def test_dang_xuat_quan_tri_thi_mat_quyen_ngay() -> None:
    client, engine = make_client([])
    admin = admin_client(client, engine)
    assert admin.post("/auth/logout").status_code == 204
    assert admin.get("/admin/corpus-status").status_code == 401


def test_khong_tu_dang_ky_thanh_admin_duoc() -> None:
    client, _ = make_client([])
    r = client.post(
        "/auth/register",
        json={"email": "x@example.com", "password": "mat-khau-dai-123", "role": "admin"},
    )
    assert r.status_code == 422  # trường lạ bị từ chối, không có đường nào tự nâng quyền
    r = client.post(
        "/auth/register", json={"email": "x@example.com", "password": "mat-khau-dai-123"}
    )
    assert r.json()["role"] == "user"


def test_mat_khau_chung_cu_khong_con_tac_dung() -> None:
    client, _ = make_client([])
    r = client.get("/admin/corpus-status", headers={"Authorization": f"Bearer {ADMIN_PASSWORD}"})
    assert r.status_code == 401


# --- hàng đợi leo thang ---


def test_hang_doi_moi_nhat_truoc_loc_theo_ly_do_va_phan_trang() -> None:
    client, engine = make_client([])
    seed_escalations(engine)
    admin = admin_client(client, engine)
    body = admin.get("/admin/escalations").json()
    assert body["total"] == 3
    assert [i["reason"] for i in body["items"]] == [
        "missing_document",
        "retrieval_miss",
        "out_of_scope",
    ]
    assert body["items"][1]["tool_trace"][0]["name"] == "search_legal"
    page = admin.get("/admin/escalations?page=2&page_size=2").json()
    assert page["total"] == 3 and [i["reason"] for i in page["items"]] == ["out_of_scope"]
    only = admin.get("/admin/escalations?reason=retrieval_miss").json()
    assert only["total"] == 1 and only["items"][0]["question"] == "Lương tối thiểu vùng V?"
    assert admin.get("/admin/escalations?reason=khac").status_code == 422


def test_xuat_csv_co_bom_va_vo_hieu_cong_thuc() -> None:
    client, engine = make_client([])
    seed_escalations(engine)
    r = admin_client(client, engine).get("/admin/escalations?format=csv&reason=out_of_scope")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "escalations.csv" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")
    rows = list(csv.DictReader(io.StringIO(text.removeprefix("﻿"))))
    assert len(rows) == 1 and rows[0]["question"] == '\'=HYPERLINK("http://x")'


# --- AD06: trạng thái dữ liệu ---


def test_trang_thai_du_lieu_day_du() -> None:
    client, engine = make_client(
        [],
        qdrant=lambda: QdrantInfo(points=32729, status="green"),
        settings_overrides={"index_id": "2026-10-01-v10"},
    )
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
        db.flush()
        db.add(Article(article_id="1:1", doc_id="1", text="Điều 1."))
        db.flush()
        db.add(Clause(clause_id="1:1:1", article_id="1:1", doc_id="1", text="1."))
        db.add(DisabledDocument(doc_id="2"))
        db.commit()
    seed_escalations(engine)
    body = admin_client(client, engine).get("/admin/corpus-status").json()
    assert body["last_loaded_at"] is not None
    body.pop("last_loaded_at")
    assert body == {
        "snapshot_date": "2026-10-01",
        "documents": 2,
        "articles": 1,
        "clauses": 1,
        "chunks": 32729,
        "validity_conflicts": 1,
        "disabled_documents": 1,
        "index_status": "green",
        "index_id": "2026-10-01-v10",
        "llm_provider_kind": "vllm",
        "collection": "labor_law",
        "open_escalations": 2,
        "warnings": [],
    }


def test_corpus_status_llm_provider_kind() -> None:
    client, engine = make_client([])
    admin = admin_client(client, engine)
    assert admin.get("/admin/corpus-status").json()["llm_provider_kind"] == "vllm"


def test_escalations_actionable() -> None:
    client, engine = make_client([])
    seed_escalations(engine)
    admin = admin_client(client, engine)
    items = admin.get("/admin/escalations?actionable=true").json()["items"]
    assert {i["reason"] for i in items} == {"retrieval_miss", "missing_document"}
    items = admin.get("/admin/escalations?actionable=true&reason=retrieval_miss").json()["items"]
    assert [i["reason"] for i in items] == ["retrieval_miss"]
    body = admin.get("/admin/escalations?actionable=true&format=csv").text
    assert "HYPERLINK" not in body and "Lương tối thiểu" in body


def test_escalation_by_id() -> None:
    client, engine = make_client([])
    seed_escalations(engine)
    admin = admin_client(client, engine)
    r = admin.get("/admin/escalations/2")
    assert r.status_code == 200 and r.json()["question"] == "Lương tối thiểu vùng V?"
    assert admin.get("/admin/escalations/999").status_code == 404
    user = another_client(client)
    user.post("/auth/register", json={"email": "u@example.com", "password": "mat-khau-dai-123"})
    assert user.get("/admin/escalations/2").status_code == 403


def test_trang_thai_canh_bao_khi_thieu_du_lieu_hoac_qdrant_loi() -> None:
    client, engine = make_client([], qdrant=lambda: None)
    body = admin_client(client, engine).get("/admin/corpus-status").json()
    assert body["chunks"] is None and body["index_status"] is None and body["snapshot_date"] is None
    assert any("make load-db" in w for w in body["warnings"])
    assert any("không đọc được chỉ mục Qdrant" in w for w in body["warnings"])


def test_trang_thai_canh_bao_khi_chi_muc_chua_san_sang() -> None:
    client, engine = make_client([], qdrant=lambda: QdrantInfo(points=0, status="yellow"))
    warnings = admin_client(client, engine).get("/admin/corpus-status").json()["warnings"]
    assert any("chưa có chunk" in w for w in warnings)
    assert any("trạng thái yellow" in w for w in warnings)


def test_tai_khoan_thuong_khac_khong_dung_duoc_phien_cua_admin() -> None:
    client, engine = make_client([])
    admin_client(client, engine)
    other = another_client(client)
    assert other.get("/admin/users").status_code == 401
