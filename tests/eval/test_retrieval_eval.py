"""Recall@k, MRR, nDCG@k trên danh sách chunk dựng sẵn, và chạy end-to-end với retriever giả."""

from __future__ import annotations

from datetime import date

from qdrant_client import QdrantClient
from tests.retrieval.fakes import FakeEmbedder, FakeReranker, corpus, make_chunk, seed

from lawrag.eval.retrieval_eval import (
    chunk_matches,
    evaluate,
    mrr,
    ndcg_at_k,
    recall_at_k,
    render_markdown,
)
from lawrag.eval.testset import ExpectedRef, Question
from lawrag.retrieval.hit import Hit
from lawrag.retrieval.keyword import SparseSearch
from lawrag.retrieval.retriever import Retriever
from lawrag.retrieval.semantic import SemanticSearch

A98 = make_chunk("139264", "98", "Điều 98 làm thêm giờ")
A46 = make_chunk("139264", "46", "Điều 46 trợ cấp thôi việc")
A98_K1 = make_chunk("139264", "98", "Khoản 1 Điều 98", clause="1")
A98_K2 = make_chunk("139264", "98", "Khoản 2 Điều 98", clause="2")
OTHER = make_chunk("999", "1", "Luật khác")

REF98 = ExpectedRef(doc_id="139264", article_number="98")
REF98_K2 = ExpectedRef(doc_id="139264", article_number="98", clause_number="2")
REF46 = ExpectedRef(doc_id="139264", article_number="46")


def test_chunk_ca_dieu_trung_ref_cap_khoan_nhung_khoan_sai_thi_khong() -> None:
    assert chunk_matches(A98, REF98_K2)  # cả Điều chứa Khoản 2
    assert chunk_matches(A98_K2, REF98_K2)
    assert not chunk_matches(A98_K1, REF98_K2)
    assert not chunk_matches(OTHER, REF98)


def test_recall_mrr_ndcg_tren_danh_sach_dung_san() -> None:
    ranked = [OTHER, A46, A98]
    refs = [REF98, REF46]
    assert recall_at_k(ranked, refs, 1) == 0.0
    assert recall_at_k(ranked, refs, 2) == 0.5
    assert recall_at_k(ranked, refs, 3) == 1.0
    assert mrr(ranked, refs) == 0.5  # ref đầu tiên trúng ở hạng 2
    # nDCG@3: trúng ở hạng 2 và 3 -> (1/log2(3) + 1/log2(4)) / (1 + 1/log2(3))
    expected = (1 / 1.5849625 + 0.5) / (1 + 1 / 1.5849625)
    assert abs(ndcg_at_k(ranked, refs, 3) - expected) < 1e-6
    assert ndcg_at_k([A98, A46], refs, 2) == 1.0


def test_mot_ref_khong_duoc_tinh_hai_lan_khi_hai_chunk_cung_trung() -> None:
    # Hai chunk Khoản của cùng Điều 98: ref cấp Điều chỉ được tính một lần
    assert recall_at_k([A98_K1, A98_K2], [REF98], 2) == 1.0
    assert ndcg_at_k([A98_K1, A98_K2], [REF98], 2) == 1.0


def _questions() -> list[Question]:
    return [
        Question(
            id="d1",
            group=1,
            question="Người lao động làm thêm giờ được trả lương thế nào",
            expected_refs=[REF98],
            split="dev",
        ),
        Question(
            id="d2",
            group=5,
            question="Trợ cấp thôi việc mỗi năm làm việc bao nhiêu",
            expected_refs=[REF46],
            expected_value=0.5,
            split="dev",
        ),
        Question(
            id="t1",
            group=1,
            question="Câu này thuộc test, không chạy",
            expected_refs=[REF98],
            split="test",
        ),
        Question(
            id="r1", group=4, question="Hỏi về đất đai", expected_outcome="refused", split="dev"
        ),
    ]


def test_evaluate_loc_theo_split_bo_qua_nhom_4_va_gop_theo_nhom() -> None:
    client = QdrantClient(":memory:")
    seed(client, "test", corpus(), FakeEmbedder())
    embedder = FakeEmbedder()
    retriever = Retriever(
        SemanticSearch(client, "test", embedder),
        SparseSearch(client, "test", embedder),
        FakeReranker(),
        top_k=5,
        keep=5,
    )
    report = evaluate(retriever.search, _questions(), split="dev", ks=(1, 3))

    assert [r.id for r in report.results] == ["d1", "d2"]
    assert report.skipped == 1
    assert set(report.by_group()) == {1, 5}
    assert report.overall()["recall@3"] == 1.0
    assert report.overall()["n"] == 2

    text = render_markdown(report, today=date(2026, 9, 16))
    assert "| **Tổng** | 2 |" in text and "R@1" in text and "Bỏ qua 1 câu" in text
    assert report.to_dict()["by_group"]["1"]["mrr"] == 1.0


def test_search_khong_tra_gi_thi_diem_bang_khong() -> None:
    def empty(_: str) -> list[Hit]:
        return []

    report = evaluate(empty, _questions()[:1])
    assert report.overall()["recall@10"] == 0.0 and report.overall()["mrr"] == 0.0
