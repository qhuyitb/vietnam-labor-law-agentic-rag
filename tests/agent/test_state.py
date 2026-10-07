"""State của graph: giá trị mặc định, ghép bản cập nhật từng phần, reducer, và lưu checkpoint."""

from __future__ import annotations

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from tests.retrieval.fakes import make_chunk

from lawrag.agent.state import (
    ChatTurn,
    Citation,
    Critique,
    State,
    ToolCallRecord,
    new_state,
)
from lawrag.tools.base import Passage


def passage(article: str, text: str, clause: str | None = None) -> Passage:
    chunk = make_chunk("139264", article, text, clause=clause, doc_num="45/2019/QH14")
    return Passage.from_chunk(chunk, score=0.97)


def test_new_state_starts_with_empty_counters_and_lists():
    state = new_state("Thử việc tối đa bao lâu?")
    assert state["question"] == "Thử việc tối đa bao lâu?"
    assert state["retrieved"] == [] and state["context"] == [] and state["tool_trace"] == []
    assert state["tool_cache"] == {} and state["warnings"] == [] and state["related_docs"] == []
    assert state["iteration"] == 0 and state["tool_call_count"] == 0 and state["regenerations"] == 0
    assert state["truncated"] is False
    assert "outcome" not in state  # chưa kết thúc thì chưa có kết quả


def test_new_state_copies_history_instead_of_sharing_it():
    history = [ChatTurn(role="user", content="Tôi làm ở công ty may.")]
    state = new_state("Vậy nghỉ phép mấy ngày?", history)
    history.append(ChatTurn(role="assistant", content="x"))
    assert len(state["chat_history"]) == 1


def _graph(checkpointer=None):
    """Ba node giả: hai lượt truy xuất cộng dồn, một node lọc ghi context, một node trả lời."""

    def retrieve_a(state: State) -> State:
        return {
            "retrieved": [passage("25", "Thời gian thử việc không quá 60 ngày...", clause="2")],
            "tool_trace": [ToolCallRecord(name="search_legal", args={"query": "thử việc"})],
            "tool_call_count": state["tool_call_count"] + 1,
        }

    def retrieve_b(state: State) -> State:
        return {
            "retrieved": [passage("26", "Tiền lương thử việc ít nhất 85%...")],
            "tool_trace": [ToolCallRecord(name="get_document", args={"ref": "Điều 26"})],
            "tool_call_count": state["tool_call_count"] + 1,
            "warnings": ["văn bản hết hiệu lực một phần"],
        }

    def filter_and_answer(state: State) -> State:
        context = [p for p in state["retrieved"] if p.article_number == "25"]
        top = context[0]
        return {
            "context": context,
            "retrieval_eval": "correct",
            "final_answer": "Tối đa 60 ngày.",
            "citations": [
                Citation(
                    passage_id=top.passage_id,
                    doc_id=top.doc_id,
                    citation=top.citation,
                    quote="không quá 60 ngày",
                    verified=True,
                )
            ],
            "critique": Critique(grounded="full", complete=True),
            "outcome": "answered",
        }

    builder = StateGraph(State)
    builder.add_node("retrieve_a", retrieve_a)
    builder.add_node("retrieve_b", retrieve_b)
    builder.add_node("answer", filter_and_answer)
    builder.add_edge(START, "retrieve_a")
    builder.add_edge("retrieve_a", "retrieve_b")
    builder.add_edge("retrieve_b", "answer")
    builder.add_edge("answer", END)
    return builder.compile(checkpointer=checkpointer)


def test_retrieved_and_tool_trace_accumulate_while_context_is_replaced():
    result = _graph().invoke(new_state("Thử việc tối đa bao lâu?"))
    assert [p.article_number for p in result["retrieved"]] == ["25", "26"]
    assert [t.name for t in result["tool_trace"]] == ["search_legal", "get_document"]
    assert [p.article_number for p in result["context"]] == ["25"]
    assert result["tool_call_count"] == 2
    assert result["warnings"] == ["văn bản hết hiệu lực một phần"]
    assert result["question"] == "Thử việc tối đa bao lâu?"  # khóa không node nào đổi vẫn giữ


def test_returning_none_clears_an_accumulating_list():
    def reset(state: State) -> State:
        return {"retrieved": None}

    builder = StateGraph(State)
    builder.add_node("reset", reset)
    builder.add_edge(START, "reset")
    builder.add_edge("reset", END)
    start = new_state("q")
    start["retrieved"] = [passage("25", "x")]
    assert builder.compile().invoke(start)["retrieved"] == []


def test_state_survives_a_checkpoint_round_trip():
    """PostgresSaver dùng cùng bộ tuần tự hóa với InMemorySaver: Passage, Citation phải nguyên vẹn."""
    graph = _graph(InMemorySaver())
    config = {"configurable": {"thread_id": "t1"}}
    graph.invoke(new_state("Thử việc tối đa bao lâu?"), config)

    saved = graph.get_state(config).values
    p = saved["context"][0]
    assert isinstance(p, Passage) and p.score == 0.97 and p.doc_num == "45/2019/QH14"
    assert isinstance(saved["tool_trace"][0], ToolCallRecord)
    assert isinstance(saved["citations"][0], Citation) and saved["citations"][0].verified
    assert isinstance(saved["critique"], Critique) and saved["critique"].grounded == "full"
