"""Vòng ReAct: gọi tool thật (giả lập), ngân sách ba mức, cache lời gọi trùng."""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, ToolMessage

from lawrag.agent.nodes.retrieve import agent_retrieve, cache_key
from lawrag.agent.state import initial_state
from lawrag.config import Settings


def call(name: str, args: dict, cid: str) -> AIMessage:
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": cid}])


def ready(state: dict) -> dict:
    state["standalone_question"] = "Người lao động làm thêm giờ được trả lương thế nào?"
    state["sub_questions"] = []
    return state


def test_goi_tool_gom_passage_va_ghi_trace(make_deps) -> None:
    deps = make_deps(
        [
            call("search_legal", {"query": "làm thêm giờ trả lương"}, "c1"),
            call("get_document", {"ref": "45/2019/QH14", "article_number": "3"}, "c2"),
            AIMessage(content="ĐỦ: đã có Điều 98 và Điều 3"),
        ]
    )
    out = agent_retrieve(ready(initial_state("x")), deps)

    assert out["tool_call_count"] == 2 and out["truncated"] is False
    assert [t.name for t in out["tool_trace"]] == ["search_legal", "get_document"]
    ids = {p.chunk_id for p in out["retrieved"]}
    assert "139264:98" in ids and "139264:3" in ids
    assert out["tool_trace"][0].passages >= 1 and "đoạn" in out["tool_trace"][0].summary
    # Observation trả lại cho LLM là JSON, và các lần gọi sau thấy nó trong messages
    third_call = deps.llm.calls[2]
    tool_msgs = [m for m in third_call if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 2 and json.loads(tool_msgs[0].content)["passages"]


def test_goi_trung_tra_tu_cache_va_dung_vong_trong(make_deps) -> None:
    same = {"query": "làm thêm giờ"}
    deps = make_deps(
        [
            call("search_legal", same, "c1"),
            call("search_legal", dict(same), "c2"),
            AIMessage(content="không được gọi tới"),
        ]
    )
    out = agent_retrieve(ready(initial_state("x")), deps)
    assert out["tool_call_count"] == 1
    assert [t.cached for t in out["tool_trace"]] == [False, True]
    assert cache_key("search_legal", same) in out["tool_cache"]
    assert len(deps.llm.calls) == 2  # vòng trong dừng ngay sau lời gọi trùng


def test_het_ngan_sach_moi_lan_chay_thi_danh_dau_bi_cat(make_deps) -> None:
    deps = make_deps(
        [call("search_legal", {"query": f"câu {i}"}, f"c{i}") for i in range(6)],
        settings=Settings(max_tool_calls_per_run=3, hitl_enabled=False),
    )
    out = agent_retrieve(ready(initial_state("x")), deps)
    assert out["tool_call_count"] == 3 and out["truncated"] is True


def test_ngan_sach_tong_cua_cau_hoi_duoc_tru_dan(make_deps) -> None:
    deps = make_deps(
        [call("search_legal", {"query": "a"}, "c1"), call("search_legal", {"query": "b"}, "c2")],
        settings=Settings(max_tool_calls_total=12, max_tool_calls_per_run=4, hitl_enabled=False),
    )
    state = ready(initial_state("x"))
    state["tool_call_count"] = 11
    out = agent_retrieve(state, deps)
    assert out["tool_call_count"] == 1 and out["truncated"] is True

    state["tool_call_count"] = 12
    out = agent_retrieve(state, deps)
    assert out["truncated"] is True and "hết ngân sách" in out["warnings"][0]


def test_tool_loi_tham_so_thi_tra_error_cho_llm_khong_nem(make_deps) -> None:
    deps = make_deps(
        [
            call("calculate", {"expression": "1 +", "bad": 1}, "c1"),
            AIMessage(content="DỪNG"),
        ]
    )
    out = agent_retrieve(ready(initial_state("x")), deps)
    assert out["tool_call_count"] == 1 and out["retrieved"] == []
    assert "lỗi" in out["tool_trace"][0].summary
    assert "error" in json.loads(deps.llm.calls[1][-1].content)


def test_nhieu_tool_mot_luot_chi_chay_cai_dau(make_deps) -> None:
    deps = make_deps(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "search_legal", "args": {"query": "trợ cấp thôi việc"}, "id": "a"},
                    {"name": "search_legal", "args": {"query": "phép năm"}, "id": "b"},
                ],
            ),
            AIMessage(content="ĐỦ"),
        ]
    )
    out = agent_retrieve(ready(initial_state("x")), deps)
    assert out["tool_call_count"] == 1
    tool_msgs = [m for m in deps.llm.calls[1] if isinstance(m, ToolMessage)]
    assert [m.tool_call_id for m in tool_msgs] == ["a", "b"]
    assert "skipped" in tool_msgs[1].content


def test_khong_lay_lai_passage_da_co(make_deps) -> None:
    deps = make_deps(
        [call("search_legal", {"query": "làm thêm giờ"}, "c1"), AIMessage(content="ĐỦ")]
    )
    state = ready(initial_state("x"))
    first = agent_retrieve(state, deps)
    state["retrieved"] = first["retrieved"]
    state["tool_cache"] = {}
    deps.llm.responses.extend(
        [call("search_legal", {"query": "làm thêm giờ"}, "c2"), AIMessage(content="ĐỦ")]
    )
    second = agent_retrieve(state, deps)
    assert second["retrieved"] == []
    assert "Đã có sẵn" in deps.llm.calls[2][-1].content


def test_cau_hoi_co_thoi_diem_tu_dien_as_of_vao_tool_tim_kiem(make_deps) -> None:
    from datetime import date

    deps = make_deps(
        [
            call("search_legal", {"query": "nghỉ hằng năm"}, "c1"),
            call("calculate", {"expression": "1+1"}, "c2"),
            AIMessage(content="ĐỦ"),
        ]
    )
    state = ready(initial_state("x"))
    state["as_of"] = date(2018, 1, 1)
    out = agent_retrieve(state, deps)
    assert out["tool_trace"][0].args["as_of"] == "2018-01-01"
    assert "as_of" not in out["tool_trace"][1].args  # tool không tìm kiếm thì không đụng
    assert "ngày 2018-01-01" in deps.llm.calls[0][-1].content
