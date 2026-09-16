"""Trang hỏi đáp Streamlit: gọi backend, hiện từng bước, trích dẫn có nguyên văn, dừng chờ khi Agent hỏi lại.

    .venv/bin/streamlit run src/lawrag/ui/app.py

Backend lấy từ `LAWRAG_API_URL` (mặc định http://localhost:8080). Trạng thái hội thoại nằm trong
`st.session_state`: `messages` (để hiển thị và gửi làm lịch sử), `thread_id` (một phiên = một
thread của checkpointer), `pending_interrupt` (câu hỏi lại đang chờ người dùng).
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import streamlit as st

from lawrag.ui.client import BackendClient
from lawrag.ui.render import LEGAL_DISCLAIMER, OUTCOME_VI, citation_blocks, step_line

MAX_HISTORY_TURNS = 6


def get_client() -> BackendClient:
    if "client" not in st.session_state:
        st.session_state.client = BackendClient(
            os.environ.get("LAWRAG_API_URL", "http://localhost:8080")
        )
    return st.session_state.client


def init_state() -> None:
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("thread_id", uuid.uuid4().hex)
    st.session_state.setdefault("pending_interrupt", None)
    st.session_state.setdefault("use_stream", True)


def history_for_api() -> list[dict[str, str]]:
    turns = [
        {"role": m["role"], "content": m["content"]}
        for m in st.session_state.messages
        if m["role"] in ("user", "assistant") and m.get("content")
    ]
    return turns[-MAX_HISTORY_TURNS:]


def render_answer(response: dict[str, Any]) -> None:
    outcome = response.get("outcome")
    if outcome:
        st.caption(
            f"Kết quả: {OUTCOME_VI.get(outcome, outcome)} · {response.get('latency_ms', 0)} ms · {response.get('tool_calls', 0)} lượt tool"
        )
    st.markdown(response.get("answer", ""))
    blocks = citation_blocks(response)
    if blocks:
        st.markdown("**Trích dẫn**")
        for b in blocks:
            with st.expander(f"{b['title']} · {b['status']}"):
                st.markdown(b["text"])
                if b["url"]:
                    st.markdown(f"[Xem trên vbpl.vn]({b['url']})")
    if response.get("warnings"):
        st.warning("\n".join(f"- {w}" for w in response["warnings"]))
    if response.get("trace"):
        with st.expander("Các tool đã gọi"):
            for t in response["trace"]:
                st.markdown(
                    f"- `{t['name']}` {t['args']} — {t['summary']}"
                    + (" (cache)" if t.get("cached") else "")
                )
    st.caption(LEGAL_DISCLAIMER)


def ask(question: str) -> dict[str, Any]:
    client = get_client()
    thread_id = st.session_state.thread_id
    history = history_for_api()
    if not st.session_state.use_stream:
        return client.invoke(question, thread_id=thread_id, chat_history=history)
    response: dict[str, Any] = {}
    with st.status("Đang xử lý…", expanded=True) as box:
        for event, data in client.stream(question, thread_id=thread_id, chat_history=history):
            if event == "step":
                st.markdown(step_line(data))
            elif event == "answer":
                response = data
        box.update(label="Xong", state="complete", expanded=False)
    return response


def handle_response(response: dict[str, Any]) -> None:
    if response.get("interrupt"):
        st.session_state.pending_interrupt = response["interrupt"]
        st.session_state.messages.append(
            {"role": "assistant", "content": response["interrupt"], "kind": "clarify"}
        )
    else:
        st.session_state.pending_interrupt = None
        st.session_state.messages.append(
            {"role": "assistant", "content": response.get("answer", ""), "response": response}
        )


def main() -> None:
    st.set_page_config(page_title="Tra cứu pháp luật lao động", page_icon="⚖️", layout="wide")
    init_state()
    st.title("Tra cứu pháp luật lao động Việt Nam")
    st.caption(LEGAL_DISCLAIMER)

    with st.sidebar:
        st.session_state.use_stream = st.toggle(
            "Hiện từng bước xử lý", value=st.session_state.use_stream
        )
        if st.button("Cuộc trò chuyện mới"):
            st.session_state.messages = []
            st.session_state.thread_id = uuid.uuid4().hex
            st.session_state.pending_interrupt = None
            st.rerun()
        try:
            health = get_client().health()
            st.caption(
                "Backend: sẵn sàng"
                if health.get("llm_ready")
                else f"Backend: LLM chưa sẵn sàng ({health.get('llm_error') or 'đang chờ'})"
            )
        except Exception as exc:  # noqa: BLE001 - backend tắt thì chỉ báo, không chết trang
            st.caption(f"Không nối được backend: {exc}")

    for m in st.session_state.messages:
        with st.chat_message(m["role"]):
            if m.get("response"):
                render_answer(m["response"])
            elif m.get("kind") == "clarify":
                st.info(f"Agent cần thêm thông tin: {m['content']}")
            else:
                st.markdown(m["content"])

    placeholder = (
        "Trả lời câu hỏi của Agent…"
        if st.session_state.pending_interrupt
        else "Đặt câu hỏi về pháp luật lao động…"
    )
    text = st.chat_input(placeholder, key="chat")
    if not text:
        return
    st.session_state.messages.append({"role": "user", "content": text})
    with st.chat_message("user"):
        st.markdown(text)
    with st.chat_message("assistant"):
        try:
            if st.session_state.pending_interrupt:
                response = get_client().resume(st.session_state.thread_id, text)
            else:
                response = ask(text)
        except Exception as exc:  # noqa: BLE001 - lỗi backend hiện cho người dùng
            st.error(f"Backend lỗi: {exc}")
            return
        handle_response(response)
        if response.get("interrupt"):
            st.info(f"Agent cần thêm thông tin: {response['interrupt']}")
        else:
            render_answer(response)


if __name__ == "__main__" or st.runtime.exists():
    main()
