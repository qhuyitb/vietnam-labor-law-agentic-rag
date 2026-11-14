"""API công khai của cổng thông tin: số liệu, tra cứu văn bản, nội dung Điều."""

from __future__ import annotations

from datetime import date

from sqlalchemy.orm import Session
from tests.api.helpers import make_client
from tests.api.test_admin_documents import DECREE, LAW, seed

from lawrag.storage.models import ArticleStatus, DisabledDocument, DocRelation, Snapshot


def client_with_docs():
    client, engine = make_client()
    seed(engine)
    with Session(engine) as db:
        db.add(Snapshot(snapshot_date=date(2026, 10, 1)))
        db.commit()
    return client, engine


def disable(engine, doc_id):
    with Session(engine) as db:
        db.add(DisabledDocument(doc_id=doc_id, reason="dữ liệu lỗi"))
        db.commit()


def test_khong_can_dang_nhap_va_so_lieu_kho() -> None:
    client, _ = client_with_docs()
    stats = client.get("/public/stats").json()
    assert stats["snapshot_date"] == "2026-10-01"
    assert (stats["documents"], stats["in_force_documents"]) == (3, 2)
    assert (stats["articles"], stats["clauses"]) == (2, 1)


def test_tra_cuu_loc_va_phan_trang() -> None:
    client, _ = client_with_docs()
    page = client.get("/public/documents").json()
    assert page["total"] == 3
    assert [d["doc_id"] for d in page["items"]] == [DECREE, "1", LAW]  # mới ban hành trước
    assert "disabled" not in page["items"][0] and "validity_conflict" not in page["items"][0]
    assert client.get("/public/documents?q=45/2019").json()["items"][0]["doc_id"] == LAW
    assert client.get("/public/documents?eff_effect=expired_total").json()["total"] == 1
    assert client.get("/public/documents?doc_type=Nghị định").json()["total"] == 2
    assert client.get("/public/documents?page_size=51").status_code == 422
    assert client.get("/public/document-types").json() == ["Nghị định", "Bộ luật"]


def test_chi_tiet_van_ban_co_muc_luc_dieu_va_noi_dung_dieu() -> None:
    client, _ = client_with_docs()
    doc = client.get(f"/public/documents/{LAW}").json()
    assert doc["doc_num"] == "45/2019/QH14"
    assert [a["number"] for a in doc["articles"]] == ["98", "99"]
    assert doc["relation_total"] >= 1
    article = client.get(f"/public/articles/{LAW}:98").json()
    assert article["text"] == "Điều 98." and article["doc_id"] == LAW
    assert client.get("/public/documents/khong-co").status_code == 404
    assert client.get("/public/articles/khong-co").status_code == 404


def test_van_ban_ngung_su_dung_bi_an() -> None:
    client, engine = client_with_docs()
    disable(engine, LAW)
    assert client.get("/public/stats").json()["documents"] == 2
    assert client.get("/public/stats").json()["articles"] == 0
    assert LAW not in [d["doc_id"] for d in client.get("/public/documents").json()["items"]]
    assert client.get(f"/public/documents/{LAW}").status_code == 404
    assert client.get(f"/public/articles/{LAW}:98").status_code == 404


def test_dieu_tra_ve_su_kien_hieu_luc_cua_dieu_va_khoan() -> None:
    # Review #133 W8: Khoản hết hiệu lực thì `eff_effect` của Điều để trống, sự kiện nằm ở bảng
    # article_status
    client, engine = client_with_docs()
    with Session(engine) as db:
        db.add_all(
            [
                ArticleStatus(
                    doc_id=LAW,
                    article_id=f"{LAW}:98",
                    provision_text="Khoản 2, Điều 98",
                    status_code="HHL",
                    effect="expired_total",
                    event_date=date(2025, 7, 1),
                    source_doc_id=DECREE,
                    source="history",
                ),
                ArticleStatus(
                    doc_id=LAW,
                    article_id=f"{LAW}:98",
                    provision_text="Khoản 1, Điều 98",
                    status_code="HHL",
                    effect="expired_total",
                    event_date=date(2024, 1, 1),
                    source_doc_id="ngoai-kho",
                    source="amending_text",
                ),
            ]
        )
        db.commit()
    article = client.get(f"/public/articles/{LAW}:98").json()
    assert article["eff_effect"] is None
    events = article["validity_events"]
    assert [e["provision_text"] for e in events] == ["Khoản 1, Điều 98", "Khoản 2, Điều 98"]
    assert events[1]["source_doc_num"] == "293/2025/NĐ-CP" and events[1]["source_in_corpus"] is True
    assert events[0]["source_doc_num"] is None and events[0]["source_in_corpus"] is False
    assert client.get(f"/public/articles/{LAW}:99").json()["validity_events"] == []


def test_quan_he_quan_trong_xep_truoc_khi_cat(monkeypatch) -> None:
    # Review #133 W8: nhiều "Căn cứ ban hành" có id nhỏ không đẩy văn bản hướng dẫn ra khỏi danh sách
    from lawrag.api import admin_documents

    client, engine = client_with_docs()
    with Session(engine) as db:
        db.add_all(
            DocRelation(
                source_doc_id=LAW,
                target_doc_id=f"cc{i}",
                reference_type=3,
                label_vi="Căn cứ ban hành",
                group="open_citation",
            )
            for i in range(5)
        )
        db.commit()
        db.add(
            DocRelation(
                source_doc_id="1",
                target_doc_id=LAW,
                reference_type=10,
                label_vi="Văn bản được sửa đổi bổ sung",
                group="genealogy",
            )
        )
        db.commit()
    monkeypatch.setattr(admin_documents, "MAX_RELATIONS", 2)
    doc = client.get(f"/public/documents/{LAW}").json()
    assert doc["relation_total"] > 2
    assert [r["other_doc_id"] for r in doc["relations"]] == [DECREE, "1"]  # mã 9 rồi mã 10
