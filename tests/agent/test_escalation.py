"""Bước record_escalation: ghi hàng đợi leo thang, không làm hỏng câu trả lời khi ghi lỗi."""

from __future__ import annotations

import json

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from tests.agent.fakes import ScriptedChat, make_retriever, settings
from tests.retrieval.fakes import make_chunk

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.escalation import record_escalation
from lawrag.agent.state import MissingDoc, ToolCallRecord, new_state
from lawrag.storage.models import Base, Escalation
from lawrag.tools.base import Passage

P = Passage.from_chunk(make_chunk("139264", "98", "ít nhất bằng 150%", doc_num="45/2019/QH14"))


def deps(engine):
    return AgentDeps(
        settings=settings(),
        retriever=make_retriever([]),
        llm=ScriptedChat(),
        escalation_engine=engine,
    )


def finished(**fields):
    s = new_state("Nghị định 999/2020 nói gì?")
    s.update(
        {
            "standalone_question": "Nội dung Nghị định 999/2020/NĐ-CP?",
            "context": [P],
            "tool_trace": [
                ToolCallRecord(name="get_document", args={"ref": "999/2020/NĐ-CP"}, found=False)
            ],
            **fields,
        }
    )
    return s


def test_ghi_dong_escalation_kem_ngu_canh_va_chuoi_tool() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    missing = MissingDoc(ref="999/2020/NĐ-CP", doc_num="999/2020/NĐ-CP", url="https://vbpl.vn/x--1")
    out = record_escalation(
        finished(escalation_reason="missing_document", missing_docs=[missing]), deps(engine)
    )
    assert out == {}
    with Session(engine) as session:
        [row] = session.scalars(select(Escalation))
    assert row.reason == "missing_document" and row.missing_doc_ref == "999/2020/NĐ-CP"
    assert row.question == "Nội dung Nghị định 999/2020/NĐ-CP?"
    assert json.loads(row.tool_trace)[0]["name"] == "get_document"
    assert json.loads(row.retrieved_context)[0]["passage_id"] == "139264:98"


def test_khong_co_ly_do_hoac_khong_co_engine_thi_bo_qua() -> None:
    assert (
        record_escalation(finished(escalation_reason=None), deps(create_engine("sqlite://"))) == {}
    )
    assert record_escalation(finished(escalation_reason="retrieval_miss"), deps(None)) == {}


def test_ghi_loi_chi_canh_bao() -> None:
    out = record_escalation(
        finished(escalation_reason="retrieval_miss"), deps(create_engine("sqlite://"))
    )
    assert out == {"warnings": ["không ghi được hàng đợi leo thang"]}
