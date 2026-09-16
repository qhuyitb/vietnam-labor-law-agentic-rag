"""Trang quản trị: khối trạng thái kho ở đầu, rồi hàng đợi leo thang (lọc theo lý do, xuất CSV, đánh dấu đã xem)."""

from __future__ import annotations

import streamlit as st

from lawrag.ui.app import get_client
from lawrag.ui.render import REASON_VI, escalations_csv, status_lines


def main() -> None:
    st.set_page_config(page_title="Quản trị", page_icon="🗂️", layout="wide")
    st.title("Quản trị kho và hàng đợi leo thang")
    client = get_client()

    st.subheader("Trạng thái kho")
    try:
        status = client.status()
    except Exception as exc:  # noqa: BLE001
        st.error(f"Không nối được backend: {exc}")
        return
    cols = st.columns(4)
    for i, (label, value) in enumerate(status_lines(status)):
        cols[i % 4].metric(label, value)

    st.subheader("Hàng đợi leo thang")
    c1, c2 = st.columns(2)
    reason = c1.selectbox(
        "Lý do", ["(tất cả)", *REASON_VI], format_func=lambda k: REASON_VI.get(k, k)
    )
    show_resolved = c2.checkbox("Hiện cả mục đã xử lý", value=False)
    rows = client.escalations(
        reason=None if reason == "(tất cả)" else reason,
        resolved=None if show_resolved else False,
    )
    st.caption(f"{len(rows)} mục")
    st.download_button(
        "Xuất CSV", escalations_csv(rows).encode("utf-8-sig"), "escalations.csv", "text/csv"
    )
    for r in rows:
        title = f"#{r['id']} · {REASON_VI.get(r['reason'], r['reason'])} · {r['question'][:80]}"
        with st.expander(title):
            st.markdown(f"**Câu hỏi:** {r['question']}")
            if r.get("missing_doc_ref"):
                st.markdown(f"**Văn bản thiếu:** {r['missing_doc_ref']}")
            if r.get("retrieved_context"):
                st.text_area(
                    "Ngữ cảnh đã truy xuất", r["retrieved_context"], height=160, key=f"ctx{r['id']}"
                )
            if r.get("tool_trace"):
                st.code(r["tool_trace"], language="json")
            if not r.get("resolved") and st.button("Đánh dấu đã xem", key=f"resolve{r['id']}"):
                client.resolve(r["id"])
                st.rerun()


if __name__ == "__main__" or st.runtime.exists():
    main()
