"""Quản lý văn bản (AD04): danh sách, chi tiết, ngừng sử dụng và tác dụng ngay lên câu trả lời."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.agent.fakes import intake_json, search
from tests.agent.test_agent_graph import DONE, MIN_WAGE, happy
from tests.api.helpers import admin_client, another_client, make_client

from lawrag.storage.models import (
    Article,
    Clause,
    DisabledDocument,
    DocRelation,
    Document,
    ExternalDocument,
)

LAW = "139264"
DECREE = "183939"  # văn bản StubRetriever của test agent trả về cho mọi câu hỏi


def seed(engine) -> None:
    with Session(engine) as db:
        db.add_all(
            [
                Document(
                    doc_id=LAW,
                    doc_num="45/2019/QH14",
                    title="Bộ luật Lao động",
                    doc_type="Bộ luật",
                    issue_date=date(2019, 11, 20),
                    eff_effect="in_force",
                    source_url="https://vbpl.vn/139264",
                ),
                Document(
                    doc_id=DECREE,
                    doc_num="293/2025/NĐ-CP",
                    title="Nghị định quy định mức lương tối thiểu",
                    doc_type="Nghị định",
                    issue_date=date(2025, 11, 10),
                    eff_effect="in_force",
                    validity_conflict=True,
                    validity_conflict_note="nguồn ghi hết hiệu lực nhưng chưa có văn bản thay",
                ),
                Document(
                    doc_id="1",
                    doc_num="74/2024/NĐ-CP",
                    title="Nghị định cũ về lương tối thiểu",
                    doc_type="Nghị định",
                    issue_date=date(2024, 6, 30),
                    eff_effect="expired_total",
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                Article(article_id=f"{LAW}:98", doc_id=LAW, number="98", text="Điều 98."),
                Article(article_id=f"{LAW}:99", doc_id=LAW, number="99", text="Điều 99."),
            ]
        )
        db.flush()
        db.add(Clause(clause_id=f"{LAW}:98:1", article_id=f"{LAW}:98", doc_id=LAW, text="1."))
        db.add_all(
            [
                DocRelation(
                    source_doc_id=DECREE,
                    target_doc_id=LAW,
                    reference_type=9,
                    label_vi="Hướng dẫn",
                    group="genealogy",
                ),
                DocRelation(
                    source_doc_id=LAW,
                    target_doc_id="999",
                    reference_type=4,
                    label_vi="Dẫn chiếu",
                    group="open_citation",
                ),
            ]
        )
        db.add(ExternalDocument(doc_id="999", name="Luật Việc làm 2013", doc_num="38/2013/QH13"))
        db.commit()


def test_danh_sach_van_ban_moi_ban_hanh_truoc_tim_va_loc() -> None:
    client, engine = make_client([])
    seed(engine)
    admin = admin_client(client, engine)
    body = admin.get("/admin/documents").json()
    assert body["total"] == 3
    assert [d["doc_id"] for d in body["items"]] == [DECREE, "1", LAW]
    assert all(d["disabled"] is False for d in body["items"])
    assert admin.get("/admin/documents?q=45/2019").json()["items"][0]["doc_id"] == LAW
    assert admin.get("/admin/documents?q=lương tối thiểu").json()["total"] == 2
    assert admin.get("/admin/documents?doc_type=Nghị định").json()["total"] == 2
    assert admin.get("/admin/documents?eff_effect=expired_total").json()["total"] == 1
    conflicts = admin.get("/admin/documents?conflict=true").json()
    assert [d["doc_id"] for d in conflicts["items"]] == [DECREE]
    page = admin.get("/admin/documents?page=2&page_size=2").json()
    assert page["total"] == 3 and [d["doc_id"] for d in page["items"]] == [LAW]


def test_chi_tiet_van_ban_co_so_dieu_khoan_va_quan_he_hai_chieu() -> None:
    client, engine = make_client([])
    seed(engine)
    body = admin_client(client, engine).get(f"/admin/documents/{LAW}").json()
    assert body["doc_num"] == "45/2019/QH14" and body["articles"] == 2 and body["clauses"] == 1
    assert body["relation_total"] == 2
    relations = {r["other_doc_id"]: r for r in body["relations"]}
    assert relations[DECREE] == {
        "direction": "in",
        "label": "Hướng dẫn",
        "group": "genealogy",
        "other_doc_id": DECREE,
        "other_doc_num": "293/2025/NĐ-CP",
        "other_title": "Nghị định quy định mức lương tối thiểu",
        "in_corpus": True,
    }
    assert relations["999"]["direction"] == "out" and relations["999"]["in_corpus"] is False
    assert relations["999"]["other_doc_num"] == "38/2013/QH13"


def test_chi_tiet_van_ban_khong_co_thi_404() -> None:
    client, engine = make_client([])
    assert admin_client(client, engine).get("/admin/documents/khong-co").status_code == 404


def test_ngung_su_dung_va_dung_lai() -> None:
    client, engine = make_client([])
    seed(engine)
    admin = admin_client(client, engine)
    r = admin.post(f"/admin/documents/{DECREE}/disable", json={"reason": " chờ đối chiếu "})
    assert r.status_code == 200
    body = r.json()
    assert body["disabled"] is True and body["disabled_reason"] == "chờ đối chiếu"
    assert admin.get("/admin/documents?disabled=true").json()["items"][0]["doc_id"] == DECREE
    assert admin.get("/admin/documents?disabled=false").json()["total"] == 2
    assert admin.get(f"/admin/documents/{DECREE}").json()["disabled"] is True
    # ngừng lần hai giữ nguyên lần đầu
    again = admin.post(f"/admin/documents/{DECREE}/disable", json={"reason": "khác"}).json()
    assert again["disabled_reason"] == "chờ đối chiếu"
    with Session(engine) as db:
        [row] = db.scalars(select(DisabledDocument))
    assert row.disabled_by == admin.get("/auth/me").json()["id"]

    r = admin.post(f"/admin/documents/{DECREE}/enable")
    assert r.status_code == 200 and r.json()["disabled"] is False
    assert admin.get("/admin/documents?disabled=true").json()["total"] == 0
    assert admin.post("/admin/documents/khong-co/disable").status_code == 404
    assert admin.post("/admin/documents/khong-co/enable").status_code == 404


def test_ngung_su_dung_co_tac_dung_ngay_len_cau_tra_loi() -> None:
    # Câu 1 trả lời bình thường bằng 293/2025; sau khi ngừng, câu 2 không còn đoạn nào để dựa vào
    replies = [*happy(), intake_json(MIN_WAGE), search(MIN_WAGE), DONE]
    client, engine = make_client(replies, max_iterations=1)
    seed(engine)
    user = another_client(client)
    first = user.post("/invoke", json={"question": MIN_WAGE}).json()
    assert first["outcome"] == "answered"
    assert [c["doc_id"] for c in first["citations"]] == [DECREE]

    admin_client(client, engine).post(f"/admin/documents/{DECREE}/disable")
    second = user.post("/invoke", json={"question": MIN_WAGE}).json()
    assert second["outcome"] == "no_basis" and second["citations"] == []
    assert any("ngừng sử dụng: 293/2025/NĐ-CP" in w for w in second["warnings"])


def test_tai_khoan_thuong_khong_ngung_duoc_van_ban() -> None:
    client, engine = make_client([])
    seed(engine)
    user = another_client(client)
    user.post("/auth/register", json={"email": "u@example.com", "password": "mat-khau-dai-123"})
    assert user.post(f"/admin/documents/{DECREE}/disable").status_code == 403
    assert user.get("/admin/documents").status_code == 403
