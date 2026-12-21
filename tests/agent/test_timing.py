"""Test `NodeTimer`: đo theo node của graph, gán lượt LLM đúng node, không đổi kết quả."""

from __future__ import annotations

from typing import TypedDict

from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from tests.agent.fakes import ScriptedChat

from lawrag.agent.timing import NodeTimer, aggregate


class S(TypedDict, total=False):
    x: str


def _reply(text: str, tokens_in: int, tokens_out: int) -> AIMessage:
    return AIMessage(
        content=text,
        usage_metadata={
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "total_tokens": tokens_in + tokens_out,
        },
    )


def _graph(llm: ScriptedChat, *, ask: bool = False):  # noqa: ANN202
    def intake(s: S) -> S:
        return {"x": llm.invoke("a").content}

    def generate(s: S) -> S:
        # Hai lượt LLM trong một node, lượt sau qua một chain lồng (không được tính là node)
        first = llm.invoke("b").content
        second = (llm | (lambda m: m.content)).invoke("c")
        return {"x": s["x"] + first + second}

    def ask_user(s: S) -> S:
        return {"x": s["x"] + interrupt("hỏi lại")}

    g = StateGraph(S)
    g.add_node("intake", intake)
    g.add_node("generate", generate)
    g.add_edge(START, "intake")
    g.add_edge("intake", "generate")
    if ask:
        g.add_node("ask_user", ask_user)
        g.add_edge("generate", "ask_user")
        g.add_edge("ask_user", END)
        return g.compile(checkpointer=InMemorySaver())
    g.add_edge("generate", END)
    return g.compile()


def test_do_theo_node_va_gan_luot_llm_dung_node() -> None:
    llm = ScriptedChat(replies=[_reply("1", 100, 10), _reply("2", 200, 20), _reply("3", 300, 30)])
    timer = NodeTimer()
    out = _graph(llm).invoke({"x": ""}, {"callbacks": [timer]})
    assert out == {"x": "123"}  # bộ đo không đổi kết quả
    stats = timer.summary()
    assert set(stats) == {"intake", "generate"}
    assert stats["intake"]["calls"] == 1 and stats["intake"]["llm_calls"] == 1
    assert stats["generate"]["calls"] == 1 and stats["generate"]["llm_calls"] == 2
    assert stats["intake"]["prompt_tokens"] == 100 and stats["intake"]["completion_tokens"] == 10
    assert stats["generate"]["prompt_tokens"] == 500
    assert stats["generate"]["completion_tokens"] == 50
    for entry in stats.values():
        assert entry["s"] >= entry["llm_s"] >= 0


def test_node_dung_bang_interrupt_van_duoc_tinh() -> None:
    llm = ScriptedChat(replies=[_reply("1", 1, 1), _reply("2", 1, 1), _reply("3", 1, 1)])
    timer = NodeTimer()
    _graph(llm, ask=True).invoke(
        {"x": ""}, {"callbacks": [timer], "configurable": {"thread_id": "t"}}
    )
    assert timer.summary()["ask_user"]["calls"] == 1
    assert timer.summary()["ask_user"]["llm_calls"] == 0


def test_aggregate_cong_nhieu_cau_va_dem_so_cau() -> None:
    one = {"intake": {"calls": 1, "s": 1.0, "llm_calls": 1, "llm_s": 0.8}}
    two = {
        "intake": {"calls": 1, "s": 2.0, "llm_calls": 1, "llm_s": 1.5},
        "generate": {"calls": 2, "s": 4.0, "llm_calls": 2, "llm_s": 3.0, "completion_tokens": 7},
    }
    total = aggregate([one, two])
    assert total["intake"]["questions"] == 2 and total["intake"]["s"] == 3.0
    assert total["generate"]["questions"] == 1 and total["generate"]["completion_tokens"] == 7
    assert total["intake"]["prompt_tokens"] == 0
