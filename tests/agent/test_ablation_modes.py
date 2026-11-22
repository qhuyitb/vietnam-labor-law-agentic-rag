"""Cấu hình so sánh 1 (không RAG) và 2 (chỉ semantic) trong `run_baseline` (đề cương mục 5)."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage
from tests.agent.fakes import ScriptedChat, answer_json, make_retriever, settings
from tests.agent.test_run_baseline import CHUNK, q, write

from lawrag.agent.deps import AgentDeps
from lawrag.agent.graph import build_baseline_graph, build_no_rag_graph, run_question
from lawrag.agent.run_baseline import main
from lawrag.retrieval.retriever import Retriever


class NoRerank:
    """Reranker giả: cấu hình 2 không được gọi rerank."""

    def score(self, query, texts):  # noqa: ANN001, ANN201
        raise AssertionError("cấu hình chỉ semantic không được rerank")


def no_rag_json(answer: str, citations: list[dict], *, has_basis: bool = True) -> AIMessage:
    body = {"answer": answer, "citations": citations, "has_basis": has_basis}
    return AIMessage(content=json.dumps(body, ensure_ascii=False))


def _run(tmp_path, graph: str, llm: ScriptedChat, deps_kw: dict | None = None) -> tuple[int, dict]:
    d = AgentDeps(
        settings=settings(), retriever=make_retriever([CHUNK]), llm=llm, **(deps_kw or {})
    )
    out = tmp_path / "out.jsonl"
    args = ["--graph", graph, "--file", str(write(tmp_path, [q("q1-01")])), "--out", str(out)]
    code = main([*args, "--no-checkpoint"], deps=d)
    return code, json.loads(out.read_text(encoding="utf-8").splitlines()[0])


def test_semantic_chi_dense_khong_sparse_khong_rerank(tmp_path, monkeypatch) -> None:
    def no_hybrid(*_a, **_k):  # noqa: ANN002, ANN003, ANN202
        raise AssertionError("cấu hình chỉ semantic không được đi đường hybrid")

    monkeypatch.setattr(Retriever, "candidates", no_hybrid)
    llm = ScriptedChat(replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])])
    code, row = _run(tmp_path, "semantic", llm, {"reranker": NoRerank()})
    assert code == 0 and row["error"] is None
    assert row["outcome"] == "answered" and row["citations_in_context"] == 1
    assert [p["passage_id"] for p in row["context"]] == ["139264:98"]
    assert row["config"]["graph"] == "semantic" and row["config"]["reranker_backend"] is None
    assert row["config"]["verify"] is False


def test_semantic_graph_ghi_dau_vet_semantic_search() -> None:
    llm = ScriptedChat(replies=[answer_json("Ít nhất 150%.", [("139264:98", "ít nhất bằng 150%")])])
    d = AgentDeps(
        settings=settings(), retriever=make_retriever([CHUNK]), llm=llm, reranker=NoRerank()
    )
    state = run_question(
        build_baseline_graph(d, retrieval="semantic"), "làm thêm giờ", thread_id="t"
    )
    assert [r.name for r in state["tool_trace"]] == ["semantic_search"]
    assert state["outcome"] == "answered"


def test_no_rag_khong_ngu_canh_va_ghi_trich_dan_tu_neu(tmp_path) -> None:
    llm = ScriptedChat(
        replies=[
            no_rag_json(
                "Ít nhất 150%.",
                [
                    {"doc_num": "45/2019/QH14", "article": "98", "clause": "1"},
                    {"doc_num": "10/2012/QH13", "article": "97", "clause": None},
                ],
            )
        ]
    )
    code, row = _run(tmp_path, "no-rag", llm)
    assert code == 0 and row["error"] is None
    assert row["outcome"] == "answered" and row["final_answer"] == "Ít nhất 150%."
    assert row["context"] == [] and row["citations_in_context"] == 0
    first, second = row["citations"]
    assert (first["doc_num"], first["article_number"], first["clause_number"]) == (
        "45/2019/QH14",
        "98",
        "1",
    )
    assert first["citation"] == "Khoản 1 Điều 98 45/2019/QH14" and first["verified"] is False
    assert second["citation"] == "Điều 97 10/2012/QH13"
    assert row["gold_hit"] is True  # gold_hit so số hiệu + Điều, không cần passage
    config = row["config"]
    assert config["graph"] == "no-rag" and config["verify"] is False
    assert config["reranker_backend"] is None
    # Prompt chỉ có câu hỏi, không có ngữ cảnh
    system, user = (m.content for m in llm.seen[0])
    assert "KHÔNG được cung cấp văn bản" in system
    assert user == "CÂU HỎI: Làm thêm giờ ngày thường trả bao nhiêu?"


def test_no_rag_khong_chac_thi_no_basis() -> None:
    llm = ScriptedChat(replies=[no_rag_json("Tôi không chắc mức này.", [], has_basis=False)])
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    state = run_question(build_no_rag_graph(d), "câu hỏi", thread_id="t")
    assert state["outcome"] == "no_basis" and state["has_basis"] is False
    assert state["final_answer"] == "Tôi không chắc mức này."


def test_no_rag_json_hong_thi_no_basis_kem_canh_bao() -> None:
    broken = AIMessage(content="không phải JSON")
    llm = ScriptedChat(replies=[broken, broken])
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    state = run_question(build_no_rag_graph(d), "câu hỏi", thread_id="t")
    assert state["outcome"] == "no_basis" and state["citations"] == []
    assert any("answer_no_rag lỗi" in w for w in state["warnings"])


def test_ten_file_mac_dinh_co_tien_to_cau_hinh(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    llm = ScriptedChat(replies=[no_rag_json("Ít nhất 150%.", [])])
    d = AgentDeps(settings=settings(), retriever=make_retriever([CHUNK]), llm=llm)
    args = ["--graph", "no-rag", "--file", str(write(tmp_path, [q("q1-01")]))]
    assert main([*args, "--no-checkpoint"], deps=d) == 0
    [out] = (tmp_path / "docs/results/baseline").iterdir()
    assert out.name.startswith("no-rag-dev-")
