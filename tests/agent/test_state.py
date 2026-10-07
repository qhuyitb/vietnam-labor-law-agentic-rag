"""State của graph: giá trị mặc định, ghép bản cập nhật từng phần, và lưu checkpoint được."""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from tests.retrieval.fakes import make_chunk

from lawrag.agent.state import ChatTurn, Citation, Critique, State, new_state
from lawrag.retrieval.hit import Hit


def test_new_state_starts_with_empty_counters_and_lists():
    state = new_state("Thử việc tối đa bao lâu?")
    assert state["question"] == "Thử việc tối đa bao lâu?"
    assert state["chat_history"] == [] and state["sub_questions"] == []
    assert state["retrieved_chunks"] == [] and state["citations"] == []
    assert state["iteration"] == 0 and state["tool_call_count"] == 0
    assert "outcome" not in state  # chưa kết thúc thì chưa có kết quả


def test_new_state_copies_history_instead_of_sharing_it():
    history = [ChatTurn(role="user", content="Tôi làm ở công ty may.")]
    state = new_state("Vậy nghỉ phép mấy ngày?", history)
    history.append(ChatTurn(role="assistant", content="x"))
    assert len(state["chat_history"]) == 1


def _graph(checkpointer=None):
    """Hai node giả: một node truy xuất, một node sinh câu trả lời; mỗi node chỉ trả khóa nó đổi."""
    chunk = make_chunk("139264", "25", "Thời gian thử việc không quá 60 ngày...", clause="2")

    def retrieve(state: State) -> State:
        hit = Hit(chunk=chunk, score=0.9, source="rerank", rank=1, rerank_score=0.97)
        return {
            "retrieved_chunks": [hit],
            "tool_call_count": state["tool_call_count"] + 1,
            "retrieval_eval": "correct",
        }

    def answer(state: State) -> State:
        hit = state["retrieved_chunks"][0]
        return {
            "final_answer": "Tối đa 60 ngày.",
            "citations": [
                Citation(
                    chunk_id=hit.chunk_id,
                    doc_id=hit.chunk.doc_id,
                    doc_num="45/2019/QH14",
                    article_number="25",
                    clause_number="2",
                    quote="không quá 60 ngày",
                )
            ],
            "critique": Critique(grounded="full", complete=True),
            "outcome": "answered",
        }

    builder = StateGraph(State)
    builder.add_node("retrieve", retrieve)
    builder.add_node("answer", answer)
    builder.add_edge(START, "retrieve")
    builder.add_edge("retrieve", "answer")
    builder.add_edge("answer", END)
    return builder.compile(checkpointer=checkpointer)


def test_partial_updates_from_nodes_are_merged_key_by_key():
    result = _graph().invoke(new_state("Thử việc tối đa bao lâu?"))
    assert result["question"] == "Thử việc tối đa bao lâu?"  # khóa không node nào đổi vẫn giữ
    assert result["tool_call_count"] == 1
    assert result["outcome"] == "answered"
    assert result["citations"][0].article_number == "25"


def test_state_survives_a_checkpoint_round_trip():
    """PostgresSaver dùng cùng bộ tuần tự hóa với InMemorySaver: Hit, Chunk, Citation phải nguyên vẹn."""
    graph = _graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t1"}}
    graph.invoke(new_state("Thử việc tối đa bao lâu?"), config)

    saved = graph.get_state(config).values
    hit = saved["retrieved_chunks"][0]
    assert isinstance(hit, Hit) and hit.rerank_score == 0.97
    assert hit.chunk.metadata.doc_id == "139264"
    assert isinstance(saved["citations"][0], Citation)
    assert isinstance(saved["critique"], Critique) and saved["critique"].grounded == "full"
