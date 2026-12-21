"""Node agent_retrieve (ReAct): ngân sách 4 / 12, cache lượt trùng, check_source có điều kiện,
phép tính của calculate, `as_of` mở bộ lọc hiệu lực, mô hình không gọi tool."""

from __future__ import annotations

from datetime import date

from tests.agent.fakes import (
    DONE,
    ScriptedChat,
    make_retriever,
    search,
    settings,
    tool_call,
    tool_calls,
)
from tests.retrieval.fakes import make_chunk
from tests.tools.fakes import make_engine_with_corpus
from tests.vbpl.fakes import FakeClient

from lawrag.agent.deps import AgentDeps
from lawrag.agent.nodes.agent_retrieve import agent_retrieve, text_tool_call_problem
from lawrag.agent.state import ToolCallRecord, new_state
from lawrag.agent.toolbox import TOOLS, cache_key, observation, tool_specs
from lawrag.tools.base import Passage, ToolContext
from lawrag.tools.search_legal import SearchLegalResult

CHUNK = make_chunk("139264", "98", "Vào ngày thường, ít nhất bằng 150%", doc_num="45/2019/QH14")


def run(replies, *, state=None, ctx=None, **overrides):
    llm = ScriptedChat(replies=replies)
    retriever = make_retriever([CHUNK])
    deps = AgentDeps(settings=settings(**overrides), retriever=retriever, llm=llm, tools=ctx)
    s = state or new_state("Làm thêm giờ ngày thường trả bao nhiêu?")
    return agent_retrieve(s, deps), llm


def test_tool_specs_du_8_tool_theo_de_cuong() -> None:
    names = [spec["function"]["name"] for spec in tool_specs()]
    assert names == [
        "search_legal",
        "keyword_search",
        "get_document",
        "get_document_status",
        "get_related_documents",
        "lookup_definition",
        "check_source",
        "calculate",
    ]
    assert len(TOOLS) == 8


def test_mot_luot_tim_roi_xong() -> None:
    out, llm = run([search("làm thêm giờ"), DONE])
    assert [p.passage_id for p in out["retrieved"]] == ["139264:98"]
    assert out["tool_call_count"] == 1 and out["truncated"] is False
    assert out["passage_query"] == {"139264:98": 0}
    assert out["tool_trace"][0].summary == "1 đoạn (1 mới)"
    assert out["tool_trace"][0].passage_ids == ["139264:98"]
    assert "NGÂN SÁCH: tối đa 4 lượt" in llm.seen[0][-1].content
    assert "[passage_id=139264:98]" in llm.seen[1][-1].content  # Observation


def test_cham_gioi_han_mot_lan_chay_thi_cat_va_danh_dau() -> None:
    replies = [search(f"truy vấn {i}", call_id=f"s{i}") for i in range(5)]
    # Kho giả chỉ có một đoạn nên các lượt sau không có đoạn mới; tắt luật dừng sớm để đo ngân sách
    out, llm = run(replies, max_unproductive_calls=0)
    assert out["tool_call_count"] == 4 and out["truncated"] is True
    assert len(llm.seen) == 4  # không hỏi thêm mô hình sau lượt thứ tư


def test_nhieu_tool_mot_luot_vuot_ngan_sach_thi_bo_phan_thua() -> None:
    calls = [("search_legal", {"query": f"q{i}"}) for i in range(6)]
    out, _ = run([tool_calls(calls)], max_unproductive_calls=0)
    assert out["tool_call_count"] == 4 and out["truncated"] is True
    assert len(out["tool_trace"]) == 4


def test_luot_trung_tra_tu_cache_va_dung_lan_chay_ngay() -> None:
    out, llm = run(
        [search("làm thêm giờ"), tool_call("search_legal", {"query": "làm thêm giờ"}, "s2"), DONE]
    )
    assert [r.cached for r in out["tool_trace"]] == [False, True]
    assert out["tool_call_count"] == 1  # lượt trùng không tốn ngân sách tổng
    assert len(llm.seen) == 2 and out["truncated"] is False  # không hỏi mô hình thêm lượt nào


def test_cache_song_qua_cac_vong() -> None:
    first, _ = run([search("làm thêm giờ"), DONE])
    s = new_state("q")
    s.update(
        {"tool_cache": first["tool_cache"], "iteration": 1, "retrieval_tasks": ["làm thêm giờ"]}
    )
    out, _ = run([search("làm thêm giờ"), DONE], state=s)
    assert out["tool_trace"][0].cached is True and out["tool_call_count"] == 0


def test_cham_ngan_sach_tong_thi_dung_moi_lan_chay() -> None:
    s = new_state("q")
    s.update({"tool_call_count": 11, "sub_questions": ["a", "b"]})
    out, llm = run([search("a"), DONE], state=s)
    assert out["tool_call_count"] == 12 and out["truncated"] is True
    assert any("chạm giới hạn tổng" in w for w in out["warnings"])
    assert "NGÂN SÁCH: tối đa 1 lượt" in llm.seen[0][-1].content


def test_tham_so_sai_va_tool_la_tra_loi_cho_mo_hinh() -> None:
    out, llm = run(
        [tool_calls([("search_legal", {"q": "x"}), ("web_search", {"query": "x"})]), DONE]
    )
    observations = [m.content for m in llm.seen[1] if m.type == "tool"]
    assert observations[0].startswith("LỖI: tham số của search_legal không hợp lệ")
    assert "không có tool tên 'web_search'" in observations[1]
    # Hai lượt sai không đem về đoạn nào nên node tự chạy search_legal (lượt thứ ba)
    assert out["tool_call_count"] == 3 and out["tool_trace"][-1].name == "search_legal"


def test_mo_hinh_khong_goi_tool_thi_tu_chay_search_legal() -> None:
    out, _ = run([DONE])
    assert [r.name for r in out["tool_trace"]] == ["search_legal"]
    assert out["retrieved"] and "mô hình không gọi tool" in out["warnings"][0]


def test_as_of_ep_bo_loc_validity_all() -> None:
    s = new_state("q")
    s["as_of"] = date(2024, 7, 1)
    out, llm = run([search("lương tối thiểu"), DONE], state=s)
    assert out["tool_trace"][0].args["filters"]["validity"] == "all"
    assert out["tool_trace"][0].args["filters"]["as_of"] == "2024-07-01"
    assert "THỜI ĐIỂM ÁP DỤNG: 01/07/2024" in llm.seen[0][-1].content


def dated_chunk(doc_id, frm, inferred=None):
    chunk = make_chunk(doc_id, "3", "mức lương tối thiểu vùng III", doc_num=f"{doc_id}/NĐ-CP")
    meta = chunk.metadata.model_copy(update={"eff_from": frm, "eff_to_inferred": inferred})
    return chunk.model_copy(update={"metadata": meta})


def test_as_of_loc_ngay_ngay_trong_truy_van_tim_kiem() -> None:
    """q3-12: mô hình tìm không kèm ngày; tool vẫn chỉ trả văn bản có hiệu lực vào ngày hỏi."""
    old = dated_chunk("139094", date(2020, 1, 1), inferred=date(2022, 7, 1))
    new = dated_chunk("154245", date(2022, 7, 1))
    s = new_state("Ngày 01/07/2022 mức lương tối thiểu vùng III?")
    for as_of, kept in ((date(2022, 7, 1), "154245:3"), (date(2021, 1, 1), "139094:3")):
        s["as_of"] = as_of
        llm = ScriptedChat(replies=[search("mức lương tối thiểu vùng III"), DONE])
        deps = AgentDeps(settings=settings(), retriever=make_retriever([old, new]), llm=llm)
        out = agent_retrieve(s, deps)
        assert [p.passage_id for p in out["retrieved"]] == [kept]


def test_khong_as_of_thi_khong_loc_ngay_va_mo_hinh_khong_dien_duoc() -> None:
    out, _ = run(
        [
            tool_call(
                "search_legal", {"query": "làm thêm giờ", "filters": {"as_of": "2010-01-01"}}
            ),
            DONE,
        ]
    )
    assert "as_of" not in out["tool_trace"][0].args.get("filters", {})


def test_vong_sau_co_goi_y_va_doan_da_co() -> None:
    s = new_state("q")
    s.update(
        {
            "iteration": 1,
            "missing_kind": "cross_reference",
            "retrieval_tasks": ["Nghị định hướng dẫn"],
        }
    )
    _, llm = run([DONE], state=s)
    prompt = llm.seen[0][-1].content
    assert "VIỆC CẦN TRA Ở LẦN NÀY: Nghị định hướng dẫn" in prompt
    assert "get_related_documents" in prompt


def test_check_source_chi_chay_sau_get_document_khong_thay() -> None:
    gateway = FakeClient({})
    gateway.catalog = [
        {"id": "99123", "docNum": "999/2020/NĐ-CP", "title": "Nghị định 999/2020/NĐ-CP"}
    ]
    ctx = ToolContext(engine=make_engine_with_corpus(), gateway=gateway)
    ref = "999/2020/NĐ-CP"
    out, llm = run(
        [
            tool_call("check_source", {"ref": ref}, "c0"),
            tool_call("get_document", {"ref": ref}, "g1"),
            tool_call("check_source", {"ref": ref}, "c2"),
            DONE,
        ],
        ctx=ctx,
    )
    first = [m.content for m in llm.seen[1] if m.type == "tool"][0]
    assert first.startswith("LỖI: check_source chỉ được gọi sau khi get_document")
    assert out["tool_trace"][1].found is False
    assert [m.doc_num for m in out["missing_docs"]] == ["999/2020/NĐ-CP"]
    assert out["missing_docs"][0].url.endswith("99123")


def test_calculate_ghi_phep_tinh_kem_doan_chua_cong_thuc() -> None:
    out, _ = run(
        [
            search("làm thêm giờ"),
            tool_call(
                "calculate",
                {
                    "expression": "don_gia * 150% * so_gio",
                    "variables": {"don_gia": 50000, "so_gio": 2},
                    "passage_id": "139264:98",
                },
                "k1",
            ),
            DONE,
        ]
    )
    [calc] = out["calculations"]
    assert calc.result_text == "150000" and calc.doc_id == "139264"
    assert out["warnings"] == []


def test_observation_rut_gon_doan_dai() -> None:
    long_chunk = make_chunk("1", "2", "x" * 2000, doc_num="1/2020/NĐ-CP")
    from lawrag.tools.base import Passage

    result = SearchLegalResult(
        query="q", expanded_query="q", passages=[Passage.from_chunk(long_chunk)] * 10
    )
    text = observation(result)
    assert text.count("[passage_id=") == 6 and "(còn 4 đoạn nữa không hiện)" in text
    assert "x" * 401 not in text


def test_cache_key_khong_phu_thuoc_thu_tu_khoa() -> None:
    assert cache_key("t", {"a": 1, "b": 2}) == cache_key("t", {"b": 2, "a": 1})


def test_multi_hop_luat_sang_nghi_dinh_huong_dan() -> None:
    """Luật → Nghị định: lấy văn bản hướng dẫn BLLĐ rồi tìm trong đúng văn bản đó."""
    decree = make_chunk(
        "152668", "57", "Tiền lương làm thêm giờ được tính như sau", doc_num="145/2020/NĐ-CP"
    )
    llm = ScriptedChat(
        replies=[
            tool_call(
                "get_related_documents",
                {"ref": "45/2019/QH14", "relation": "guidance", "direction": "in"},
                "r1",
            ),
            tool_call(
                "search_legal",
                {"query": "tiền lương làm thêm giờ", "filters": {"doc_nums": ["145/2020/NĐ-CP"]}},
                "s1",
            ),
            DONE,
        ]
    )
    retriever = make_retriever([CHUNK, decree])
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=retriever)
    deps = AgentDeps(settings=settings(), retriever=retriever, llm=llm, tools=ctx)
    out = agent_retrieve(new_state("Nghị định hướng dẫn tính lương làm thêm giờ?"), deps)
    related = [m.content for m in llm.seen[1] if m.type == "tool"][0]
    assert "145/2020/NĐ-CP" in related
    assert [p.passage_id for p in out["retrieved"]] == ["152668:57"]
    assert [r.name for r in out["tool_trace"]] == ["get_related_documents", "search_legal"]


def test_hai_luot_lien_khong_co_doan_moi_thi_dung_som() -> None:
    """Buổi đo 25/10: q3-22 dò quanh 9 lượt không thêm đoạn nào; luật dừng sớm cắt ở lượt thứ 2."""
    replies = [search(f"truy vấn {i}", call_id=f"s{i}") for i in range(4)]
    out, llm = run(replies)
    assert out["tool_call_count"] == 3 and out["truncated"] is False
    assert len(llm.seen) == 3  # không hỏi mô hình sau lượt dừng
    assert any("2 lượt tool liền không có đoạn mới" in w for w in out["warnings"])


def test_calculate_khong_tinh_vao_luat_dung_som() -> None:
    calc = tool_call(
        "calculate",
        {
            "expression": "don_gia * 150%",
            "variables": {"don_gia": 50000},
            "passage_id": "139264:98",
        },
        "k1",
    )
    # Truy vấn phải từ 2 ký tự (`SearchLegalInput`), nếu không lượt tìm là LỖI và không xét dừng sớm
    replies = [search("truy vấn a", "s1"), search("truy vấn b", "s2"), calc]
    out, _ = run([*replies, search("truy vấn c", "s3"), search("truy vấn d", "s4")])
    # a: 1 mới; b: 0 (1 lượt); calculate bỏ qua; c: 0 (2 lượt) → dừng, không chạy d
    assert [r.name for r in out["tool_trace"]] == [
        "search_legal",
        "search_legal",
        "calculate",
        "search_legal",
    ]


def test_dung_som_bo_qua_cac_loi_goi_con_lai_trong_cung_luot() -> None:
    calls = [("search_legal", {"query": f"q{i}"}) for i in range(4)]
    out, llm = run([tool_calls(calls)])
    assert out["tool_call_count"] == 3 and out["truncated"] is False
    assert len(llm.seen) == 1


def test_loi_goi_tool_viet_thanh_chu_duoc_doc_va_chay() -> None:
    from langchain_core.messages import AIMessage

    text = (
        "Mình sẽ tìm.\n<tool_call>\n"
        '{"name": "search_legal", "arguments": {"query": "làm thêm giờ ngày thường"}}\n'
        "</tool_call>"
    )
    out, llm = run([AIMessage(content=text), DONE])
    assert [r.name for r in out["tool_trace"]] == ["search_legal"]
    assert out["retrieved"] and out["tool_trace"][0].args == {"query": "làm thêm giờ ngày thường"}
    assert any("đọc 1 lời gọi tool từ phần chữ" in w for w in out["warnings"])
    assert not any("mô hình không gọi tool" in w for w in out["warnings"])
    assert llm.seen[1][-1].type == "tool"  # Observation đã trả về cho mô hình
    assert llm.seen[1][-2].content == "Mình sẽ tìm."  # khối <tool_call> không lặp trong phần chữ


def test_khoi_tool_call_hong_thi_bo_qua_va_chay_du_phong() -> None:
    from langchain_core.messages import AIMessage

    out, _ = run([AIMessage(content="<tool_call>{không phải json}</tool_call>")])
    assert any("mô hình không gọi tool" in w for w in out["warnings"])


def test_khong_goi_tool_thi_canh_bao_kem_dau_cau_tra_loi() -> None:
    from langchain_core.messages import AIMessage

    out, _ = run([AIMessage(content="Theo Điều 98 thì   ít nhất 150%.")])
    [warning] = [w for w in out["warnings"] if "mô hình không gọi tool" in w]
    assert "mô hình trả lời: 'Theo Điều 98 thì ít nhất 150%.'" in warning


def test_calculate_bo_sot_so_cua_cau_hoi_thi_nhac_trong_observation() -> None:
    s = new_state("Lương 50.000 đồng/giờ, làm thêm 2 giờ ngày thường thì được trả bao nhiêu?")
    calc = tool_call(
        "calculate",
        {
            "expression": "don_gia * 150%",
            "variables": {"don_gia": 50000},
            "passage_id": "139264:98",
        },
        "k1",
    )
    out, llm = run([search("làm thêm giờ"), calc, DONE], state=s)
    observation = llm.seen[2][-1].content
    assert "LƯU Ý: câu hỏi có số 2" in observation
    assert out["tool_trace"][1].summary.endswith("1 lưu ý phép tính")


ART98_CLAUSES = [
    make_chunk("139264", "98", "Vào ngày thường, ít nhất bằng 150%", clause="1"),
    make_chunk(
        "139264",
        "98",
        "Người lao động làm việc vào ban đêm thì được trả thêm ít nhất bằng 30% tiền lương",
        clause="2",
    ),
    make_chunk(
        "139264",
        "98",
        "Người lao động làm thêm giờ vào ban đêm còn được trả thêm 20% tiền lương",
        clause="3",
    ),
]


def run_clauses(replies, question="Làm thêm giờ ban đêm ngày thường thì trả lương thế nào?"):
    llm = ScriptedChat(replies=replies)
    retriever = make_retriever(ART98_CLAUSES)
    deps = AgentDeps(settings=settings(), retriever=retriever, llm=llm)
    return agent_retrieve(new_state(question), deps), llm


def test_ty_le_gop_tu_nhieu_khoan_da_truy_xuat_thi_khong_nhac() -> None:
    """Điều 98: 150% ở khoản 1, 30% ở khoản 2, 20% ở khoản 3, cả ba đoạn đều đã truy xuất.

    Soát tỷ lệ theo mọi đoạn đã truy xuất (không chỉ đoạn mang passage_id) nên không nhắc nhầm."""
    calc = tool_call(
        "calculate",
        {
            "expression": "don_gia * (150% + 30% + 20%) * so_gio",
            "variables": {"don_gia": 50000, "so_gio": 2},
            "passage_id": "139264:98:1",
        },
        "k1",
    )
    out, llm = run_clauses([search("làm thêm giờ ban đêm"), calc, DONE])
    assert len(out["retrieved"]) == 3
    observation = llm.seen[2][-1].content
    assert "LƯU Ý: tỷ lệ" not in observation


def test_passage_id_cap_dieu_ma_chi_co_doan_khoan_van_soat_ty_le() -> None:
    """passage_id cấp Điều (`139264:98`) khi chỉ có đoạn cấp Khoản: phép soát tỷ lệ vẫn chạy."""
    calc = tool_call(
        "calculate",
        {
            "expression": "don_gia * 250% * so_gio",
            "variables": {"don_gia": 50000, "so_gio": 2},
            "passage_id": "139264:98",
        },
        "k1",
    )
    out, llm = run_clauses([search("làm thêm giờ ban đêm"), calc, DONE])
    observation = llm.seen[2][-1].content
    assert "tỷ lệ 250 (250%) không có trong các đoạn đã truy xuất" in observation


def _status(article: str, call_id: str):
    return tool_call(
        "get_document_status", {"ref": "45/2019/QH14", "article_number": article}, call_id
    )


def test_tool_hieu_luc_khong_tinh_vao_luat_dung_som():
    """Buổi đo 26/10: q3-18, q3-22 dừng sau hai lượt get_document_status, chưa kịp gọi get_document."""
    retriever = make_retriever([CHUNK])
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=retriever)
    get_doc = tool_call("get_document", {"ref": "45/2019/QH14", "article_number": "98"}, "g1")
    out, _ = run(
        [search("làm thêm giờ", "s1"), _status("98", "t1"), _status("35", "t2"), get_doc, DONE],
        ctx=ctx,
    )
    assert [r.name for r in out["tool_trace"]] == [
        "search_legal",
        "get_document_status",
        "get_document_status",
        "get_document",
    ]
    assert not any("không có đoạn mới" in w for w in out["warnings"])


def test_tool_hieu_luc_vuot_gioi_han_moi_lan_chay_thi_bo_qua_va_tinh_la_khong_co_doan_moi():
    """Không có luật dừng sớm thì q3-22 (25/10) lại dò get_document_status 9 lần; chặn ở 2 lượt."""
    retriever = make_retriever([CHUNK])
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=retriever)
    replies = [_status(str(n), f"t{n}") for n in range(1, 6)]
    out, llm = run(replies, ctx=ctx, max_tool_calls_per_run=6)
    # Không đoạn nào về nên cuối cùng node tự chạy search_legal
    assert out["tool_trace"][-1].name == "search_legal"
    summaries = [r.summary for r in out["tool_trace"]][:-1]
    assert len(summaries) == 4  # 2 lượt chạy, 2 lượt bỏ qua rồi dừng sớm
    assert all(not s.startswith("bỏ qua") for s in summaries[:2])
    assert all(s.startswith("bỏ qua: get_document_status đã chạy 2 lượt") for s in summaries[2:])
    observation = [m.content for m in llm.seen[-1] if m.type == "tool"][-1]
    assert "get_document" in observation
    assert any("2 lượt tool liền không có đoạn mới" in w for w in out["warnings"])
    assert out["tool_call_count"] == 5


def test_gioi_han_tool_hieu_luc_dem_lai_o_moi_lan_chay():
    retriever = make_retriever([CHUNK])
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=retriever)
    s = new_state("q")
    s["sub_questions"] = ["câu con 1", "câu con 2"]
    replies = [_status("1", "t1"), _status("2", "t2"), DONE, _status("3", "t3"), DONE]
    out, _ = run(replies, state=s, ctx=ctx)
    statuses = [r for r in out["tool_trace"] if r.name == "get_document_status"]
    assert [r.summary.startswith("bỏ qua") for r in statuses] == [False, False, False]


def test_lan_chay_sau_thay_loi_goi_da_chay_o_lan_truoc():
    """Buổi đo 26/10, q2-38 gọi lại get_related_documents y hệt 4 lần qua các câu con và vòng."""
    retriever = make_retriever([CHUNK])
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=retriever)
    related = tool_call(
        "get_related_documents",
        {"ref": "45/2019/QH14", "relation": "guidance", "direction": "in"},
        "r1",
    )
    s = new_state("q")
    s["sub_questions"] = ["câu con 1", "câu con 2"]
    _, llm = run([related, DONE, DONE], state=s, ctx=ctx)
    first, second = llm.seen[0][-1].content, llm.seen[2][-1].content
    assert "get_related_documents(" not in first
    assert "LỜI GỌI ĐÃ CHẠY" in second
    assert "- get_related_documents(ref=45/2019/QH14, relation=guidance, direction=in)" in second


def test_loi_goi_trung_va_loi_khong_liet_ke_lai():
    s = new_state("q")
    s.update(
        {
            "iteration": 1,
            "retrieval_tasks": ["việc mới"],
            "tool_trace": [
                ToolCallRecord(name="search_legal", args={"query": "a"}, summary="1 đoạn (1 mới)"),
                ToolCallRecord(name="search_legal", args={"query": "a"}, cached=True),
                ToolCallRecord(name="search_legal", args={"q": "x"}, summary="LỖI: tham số"),
            ],
        }
    )
    _, llm = run([DONE], state=s)
    prompt = llm.seen[0][-1].content
    assert prompt.count("- search_legal(") == 1
    assert "- search_legal(query=a): 1 đoạn (1 mới)" in prompt


def test_van_ban_co_trong_kho_ma_khong_co_dieu_thi_khong_mo_check_source() -> None:
    """Lượt q3-12 ngày 26/10: get_document báo Điều không có Khoản được hỏi, văn bản vẫn có trong kho."""
    ctx = ToolContext(engine=make_engine_with_corpus(), gateway=FakeClient({}))
    out, llm = run(
        [
            tool_call("get_document", {"ref": "45/2019/QH14", "article_number": "999"}, "g1"),
            tool_call("check_source", {"ref": "45/2019/QH14"}, "c1"),
            DONE,
        ],
        ctx=ctx,
    )
    assert out["tool_trace"][0].found is True  # thấy văn bản, chỉ không có Điều đó
    second = [m.content for m in llm.seen[2] if m.type == "tool"][-1]
    assert second.startswith("LỖI: check_source chỉ được gọi sau khi get_document")


def test_loi_goi_dang_chu_hong_thi_ghi_ly_do():
    """26/10: 9–10 câu mỗi lượt có `<tool_call>` trong phần chữ mà không đọc được, không rõ vì sao."""
    assert text_tool_call_problem("không có lời gọi") is None
    unclosed = text_tool_call_problem(
        '<tool_call>\n{"name": "search_legal", "arguments": {"q": 1}}'
    )
    assert unclosed.startswith("thiếu thẻ đóng </tool_call>")
    broken = text_tool_call_problem(
        '<tool_call>\n{"name": "search_legal", "arguments": {"query": "a",}}\n</tool_call>'
    )
    assert broken.startswith("JSON hỏng (")
    assert "query" in broken


def test_co_goi_tool_ma_khong_doan_nao_thi_tu_chay_search_legal():
    """26/10 tối, q3-10: chỉ gọi tool hiệu lực/quan hệ cả ba vòng, ngữ cảnh rỗng."""
    ctx = ToolContext(engine=make_engine_with_corpus(), retriever=make_retriever([CHUNK]))
    out, _ = run([_status("98", "t1"), DONE], ctx=ctx)
    assert [r.name for r in out["tool_trace"]] == ["get_document_status", "search_legal"]
    assert [p.passage_id for p in out["retrieved"]] == ["139264:98"]
    assert any("không đem về đoạn nào, tự chạy search_legal" in w for w in out["warnings"])


def test_van_ban_chua_nap_thi_khong_tu_tim_them():
    """Nhánh "thiếu văn bản" giữ nguyên: check_source báo có trên vbpl.vn mà kho chưa nạp."""
    gateway = FakeClient({})
    gateway.catalog = [
        {"id": "99123", "docNum": "999/2020/NĐ-CP", "title": "Nghị định 999/2020/NĐ-CP"}
    ]
    ctx = ToolContext(engine=make_engine_with_corpus(), gateway=gateway)
    ref = "999/2020/NĐ-CP"
    out, _ = run(
        [
            tool_call("get_document", {"ref": ref}, "g1"),
            tool_call("check_source", {"ref": ref}, "c1"),
            DONE,
        ],
        ctx=ctx,
    )
    assert [r.name for r in out["tool_trace"]] == ["get_document", "check_source"]
    assert out["missing_docs"] and not out["retrieved"]


def test_loi_nhac_cua_calc_check_duoc_ghi_vao_phep_tinh() -> None:
    # L6, buổi đo 01/11 (q5-08): mô hình gọi lại y hệt sau lời nhắc, trùng cache, lần chạy kết thúc;
    # lời nhắc phải còn trong state để generate và self_critique thấy phép tính thiếu dữ kiện
    calc = {
        "expression": "luong_gio * 150%",
        "variables": {"luong_gio": 60000},
        "passage_id": "139264:98",
    }
    out, _ = run(
        [
            search("làm thêm giờ"),
            tool_call("calculate", calc, "k1"),
            tool_call("calculate", calc, "k2"),
        ],
        state=new_state(
            "Lương 60.000 đồng một giờ, làm thêm 3 giờ ngày thường thì được bao nhiêu?"
        ),
    )
    [c] = out["calculations"]
    assert c.result_text == "90000"
    assert len(c.notes) == 1 and "câu hỏi có số 3" in c.notes[0]


def test_co_cau_con_thi_tim_cau_doc_lap_truoc_mot_lan() -> None:
    # Buổi đo 01/11: câu con thay hẳn câu gốc, truy vấn hẹp hơn bản cơ sở (nhóm 2 lấy thiếu 13 Điều
    # gold, bản cơ sở 10) và câu con đổi nghĩa ("Mức lương tối thiểu…") làm mất dữ kiện câu gốc
    s = new_state("Làm thêm giờ ngày thường trả bao nhiêu và tối đa bao nhiêu giờ?")
    s["sub_questions"] = ["câu con 1", "câu con 2"]
    out, llm = run([DONE, DONE], state=s)
    first = out["tool_trace"][0]
    assert first.name == "search_legal" and first.args["query"] == s["question"]
    # một lượt tìm câu độc lập + mỗi câu con mô hình không gọi tool thì node tự tìm (luật cũ)
    assert out["tool_call_count"] == 3 and len(llm.seen) == 2
    assert [r.args["query"] for r in out["tool_trace"]] == [s["question"], "câu con 1", "câu con 2"]
    # Vòng sau (đã có lượt tool) hoặc không có câu con thì không tìm thêm
    s2 = new_state("Câu hỏi gốc ở vòng sau")
    s2.update({"sub_questions": ["câu con một"], "tool_call_count": 3})
    out2, _ = run([DONE], state=s2)
    assert all(r.args.get("query") != s2["question"] for r in out2["tool_trace"])


def calc_call(passage_id: str, call_id: str = "k1"):
    return tool_call(
        "calculate",
        {
            "expression": "don_gia * 150% * so_gio",
            "variables": {"don_gia": 50000, "so_gio": 2},
            "passage_id": passage_id,
        },
        call_id,
    )


def test_calculate_passage_id_chua_truy_xuat_bi_tu_choi() -> None:
    """Buổi đo 07/11: 14B chép passage_id của ví dụ trong prompt (139264:128:2) dù chưa truy xuất
    đoạn đó (q2-22, q5-05, q5-20, q5-23); trước đây chỉ có cảnh báo, phép tính vẫn được ghi."""
    out, llm = run([search("làm thêm giờ"), calc_call("139264:128:2"), DONE])
    assert out["calculations"] == []
    record = out["tool_trace"][-1]
    assert record.name == "calculate" and record.summary.startswith("LỖI")
    assert "không có trong các đoạn đã truy xuất" in llm.seen[2][-1].content


def test_calculate_passage_id_cap_khoan_cua_dieu_da_co_van_hop_le() -> None:
    out, _ = run([search("làm thêm giờ"), calc_call("139264:98:1"), DONE])
    [calc] = out["calculations"]
    assert calc.passage_id == "139264:98:1" and calc.result_text == "150000"
    assert out["warnings"] == []


def test_calculate_ma_van_ban_tron_bi_tu_choi() -> None:
    """Mã văn bản trơn (`139264`) không phải một đoạn: trước đây khớp mọi đoạn `139264:*` đã truy
    xuất nên lọt qua."""
    out, _ = run([search("làm thêm giờ"), calc_call("139264"), DONE])
    assert out["calculations"] == []
    assert out["tool_trace"][-1].summary.startswith("LỖI")


def test_followup_tai_su_dung_session_context_khong_ep_fallback() -> None:
    prior = Passage.from_chunk(
        make_chunk("139264", "98", "ít nhất bằng 300%", doc_num="45/2019/QH14")
    )
    s = new_state("vậy còn làm thêm ngày lễ thì sao?")
    s.update({"standalone_question": "Làm thêm ngày lễ hưởng bao nhiêu?", "is_followup": True})
    s["session_context"] = [prior]
    out, llm = run([DONE], state=s)
    assert [p.passage_id for p in out["retrieved"]] == ["139264:98"]
    assert out["tool_trace"] == []
    assert "ĐOẠN ĐÃ CÓ TỪ LƯỢT TRƯỚC" in llm.seen[0][-1].content
    assert not any("mô hình không gọi tool" in w for w in out["warnings"])


def test_khong_phai_followup_thi_khong_ke_thua_session_context() -> None:
    prior = Passage.from_chunk(
        make_chunk("139264", "25", "Thời gian thử việc không quá 60 ngày", doc_num="45/2019/QH14")
    )
    s = new_state("làm thêm giờ trả bao nhiêu?")
    s.update({"standalone_question": "Làm thêm giờ trả bao nhiêu?", "is_followup": False})
    s["session_context"] = [prior]
    out, llm = run([search("làm thêm giờ"), DONE], state=s)
    assert "ĐOẠN ĐÃ CÓ TỪ LƯỢT TRƯỚC" not in llm.seen[0][-1].content
    assert "139264:25" not in [p.passage_id for p in out["retrieved"]]
