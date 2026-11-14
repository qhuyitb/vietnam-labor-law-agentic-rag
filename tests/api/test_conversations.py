"""Hội thoại của tài khoản: lịch sử, quyền sở hữu, HITL, xóa, rate limit theo tài khoản."""

from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session
from tests.agent.fakes import grade_json, intake_json, search
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import another_client, make_client, sse_events
from tests.api.test_chat import ASKED, _down_graph, hitl_replies

from lawrag.agent.graph import run_config, run_question
from lawrag.api.conversations import TITLE_MAX_CHARS, make_title, record_turn
from lawrag.api.ratelimit import MemoryRateLimiter
from lawrag.api.schemas import Answer
from lawrag.storage.models import Escalation, Message, QueryLog
from lawrag.storage.models import Session as Conversation

PASSWORD = "mat-khau-dai-123"


def sign_up(client, email="a@example.com"):
    r = client.post("/auth/register", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201
    return client


def ask(client, question=MIN_WAGE, session_id=None, path="/invoke"):
    body = {"question": question, **({"session_id": session_id} if session_id else {})}
    return client.post(path, json=body)


def rows(engine, model):
    with Session(engine) as db:
        return list(db.scalars(select(model)))


def test_khach_hoi_binh_thuong_nhung_khong_co_lich_su() -> None:
    client, engine = make_client(happy())
    r = ask(client, session_id="khach-1")
    assert r.status_code == 200 and r.json()["outcome"] == "answered"
    assert rows(engine, Message) == []
    # dòng sessions của khách vẫn có (do query_logs tạo) nhưng không thuộc ai
    [conv] = rows(engine, Conversation)
    assert conv.user_id is None and conv.title is None
    for method, path in [("get", "/conversations"), ("get", "/conversations/khach-1")]:
        assert getattr(client, method)(path).status_code == 401
    assert client.delete("/conversations/khach-1").status_code == 401


def test_nguoi_dang_nhap_hoi_thi_co_hoi_thoai_voi_ten_la_cau_hoi_dau() -> None:
    client, engine = make_client(happy())
    sign_up(client)
    sid = ask(client).json()["session_id"]

    page = client.get("/conversations").json()
    assert page["total"] == 1 and page["page"] == 1
    [item] = page["items"]
    assert item["id"] == sid and item["title"] == MIN_WAGE

    detail = client.get(f"/conversations/{sid}").json()
    assert detail["id"] == sid and detail["title"] == MIN_WAGE
    user, assistant = detail["messages"]
    assert (user["role"], user["content"], user["answer"]) == ("user", MIN_WAGE, None)
    assert assistant["role"] == "assistant" and assistant["content"] == "Theo 293/2025."
    answer = assistant["answer"]
    assert answer["outcome"] == "answered" and answer["session_id"] == sid
    [citation] = answer["citations"]
    assert citation["passage_id"] == "183939:3" and citation["verified"] is True
    assert [row.outcome for row in rows(engine, QueryLog)] == ["answered"]


def test_tiep_tuc_hoi_thoai_noi_them_luot_va_dua_len_dau_danh_sach() -> None:
    client, _ = make_client([*happy(), *happy(), *happy()])
    sign_up(client)
    first = ask(client, "Câu hỏi thứ nhất").json()["session_id"]
    second = ask(client, "Câu hỏi thứ hai").json()["session_id"]
    assert [i["id"] for i in client.get("/conversations").json()["items"]] == [second, first]

    ask(client, "Hỏi tiếp ở hội thoại đầu", session_id=first)
    items = client.get("/conversations").json()["items"]
    assert [i["id"] for i in items] == [first, second]  # mới cập nhật nhất lên đầu
    assert items[0]["title"] == "Câu hỏi thứ nhất"  # tên giữ câu đầu tiên
    messages = client.get(f"/conversations/{first}").json()["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]
    assert messages[2]["content"] == "Hỏi tiếp ở hội thoại đầu"


def test_phan_trang_danh_sach() -> None:
    client, _ = make_client([r for _ in range(3) for r in happy()])
    sign_up(client)
    ids = [ask(client, f"Câu {i}").json()["session_id"] for i in range(3)]
    page1 = client.get("/conversations?page_size=2").json()
    page2 = client.get("/conversations?page=2&page_size=2").json()
    assert page1["total"] == 3 and [i["id"] for i in page1["items"]] == [ids[2], ids[1]]
    assert [i["id"] for i in page2["items"]] == [ids[0]]
    assert client.get("/conversations?page_size=101").status_code == 422


def test_chi_thay_hoi_thoai_cua_minh() -> None:
    alice, _ = make_client([*happy(), *happy()])
    sign_up(alice, "alice@example.com")
    bob = sign_up(another_client(alice), "bob@example.com")
    a = ask(alice, "Câu của Alice").json()["session_id"]
    b = ask(bob, "Câu của Bob").json()["session_id"]
    assert [i["id"] for i in alice.get("/conversations").json()["items"]] == [a]
    assert [i["id"] for i in bob.get("/conversations").json()["items"]] == [b]


def test_nguoi_khac_khong_doc_xoa_hay_hoi_tiep_tren_hoi_thoai_cua_chu() -> None:
    alice, engine = make_client(happy())
    sign_up(alice, "alice@example.com")
    sid = ask(alice).json()["session_id"]
    bob = sign_up(another_client(alice), "bob@example.com")
    guest = another_client(alice)

    for who in (bob, guest):
        assert who.get(f"/conversations/{sid}").status_code in (401, 404)
    assert bob.get(f"/conversations/{sid}").status_code == 404
    assert bob.delete(f"/conversations/{sid}").status_code == 404
    for who in (bob, guest):
        for path in ("/invoke", "/stream"):
            r = ask(who, "Chen ngang", session_id=sid, path=path)
            assert r.status_code == 404 and r.json()["detail"] == "không tìm thấy hội thoại"
        r = who.post("/resume", json={"session_id": sid, "reply": "x"})
        assert r.status_code == 404
    # hội thoại còn nguyên
    assert len(rows(engine, Message)) == 2
    assert alice.get(f"/conversations/{sid}").status_code == 200


def test_nguoi_dang_nhap_khong_nhan_nham_phien_cua_khach() -> None:
    client, _ = make_client(happy())
    assert ask(client, session_id="khach-xyz").status_code == 200  # khách, chưa đăng nhập
    sign_up(client)
    assert ask(client, session_id="khach-xyz").status_code == 404
    assert client.get("/conversations").json()["total"] == 0


def test_hai_nguoi_chon_cung_session_id_moi_thi_nguoi_den_sau_bi_tu_choi() -> None:
    alice, _ = make_client([*happy(), *happy()])
    sign_up(alice, "alice@example.com")
    bob = sign_up(another_client(alice), "bob@example.com")
    assert ask(alice, session_id="trung-id").status_code == 200
    assert ask(bob, session_id="trung-id").status_code == 404


def test_hoi_thoai_khong_co_luot_nao_khong_hien_con_hoi_loi_thi_hien() -> None:
    client, engine = make_client(graph_factory=_down_graph)  # GPU tắt
    sign_up(client)
    # Câu hỏi lỗi vẫn vào lịch sử (chi tiết ở test_failed_turns.py)
    assert ask(client, session_id="loi-gpu").status_code == 503
    assert [i["id"] for i in client.get("/conversations").json()["items"]] == ["loi-gpu"]
    # Dòng hội thoại không có lượt nào (người dùng bấm Dừng khi stream đang chạy: claim_session đã
    # tạo dòng nhưng chưa ghi gì) thì vẫn ẩn
    user_id = rows(engine, Conversation)[0].user_id
    with Session(engine) as db:
        db.add(Conversation(session_id="dung-giua-chung", user_id=user_id))
        db.commit()
    assert [i["id"] for i in client.get("/conversations").json()["items"]] == ["loi-gpu"]
    assert client.get("/conversations/dung-giua-chung").status_code == 404


def test_stream_cua_nguoi_dang_nhap_cung_ghi_lich_su() -> None:
    client, _ = make_client(happy())
    sign_up(client)
    r = ask(client, session_id="s-stream", path="/stream")
    event, data = sse_events(r.text)[-1]
    assert event == "result" and json.loads(data)["outcome"] == "answered"
    detail = client.get("/conversations/s-stream").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]


def test_hitl_luot_dung_hoi_lai_va_luot_resume_deu_vao_lich_su() -> None:
    client, engine = make_client(hitl_replies(), max_iterations=1, hitl_enabled=True)
    sign_up(client)
    sid = ask(client, session_id="s-hitl").json()["session_id"]

    paused = client.get(f"/conversations/{sid}").json()["messages"]
    assert [m["role"] for m in paused] == ["user", "assistant"]
    assert paused[1]["answer"]["awaiting_reply"] is True
    assert paused[1]["content"] == ASKED
    # Câu dừng ở hỏi lại đã ghi nhật ký, đang chờ bổ sung (review #129 B2)
    assert [(r.outcome, r.awaiting) for r in rows(engine, QueryLog)] == [("clarify", True)]

    r = client.post("/resume", json={"session_id": sid, "reply": "Hà Nội"})
    assert r.status_code == 200
    done = client.get(f"/conversations/{sid}").json()
    assert [m["content"] for m in done["messages"]][:3] == [MIN_WAGE, ASKED, "Hà Nội"]
    last = done["messages"][-1]
    assert last["answer"]["awaiting_reply"] is False and last["answer"]["outcome"] == "answered"
    assert done["title"] == MIN_WAGE
    assert [row.outcome for row in rows(engine, QueryLog)] == ["answered"]


def test_xoa_hoi_thoai_xoa_luot_hoi_dap_checkpoint_va_tach_nhat_ky() -> None:
    client, engine = make_client([*happy(), *happy()])
    sign_up(client)
    keep = ask(client, "Hội thoại giữ lại").json()["session_id"]
    sid = ask(client, "Hội thoại sẽ xóa").json()["session_id"]
    graph = client.app.state.runtime.graph()
    assert graph.get_state(run_config(thread_id=sid)).values  # checkpoint có dữ liệu

    r = client.delete(f"/conversations/{sid}")
    assert r.status_code == 204
    assert client.get(f"/conversations/{sid}").status_code == 404
    assert [i["id"] for i in client.get("/conversations").json()["items"]] == [keep]
    # lượt hỏi đáp và dòng hội thoại mất; hội thoại kia còn nguyên
    assert {m.session_id for m in rows(engine, Message)} == {keep}
    assert [c.session_id for c in rows(engine, Conversation)] == [keep]
    # checkpoint của graph bị xóa, không để ngữ cảnh cũ cho ai tạo lại cùng id
    assert not graph.get_state(run_config(thread_id=sid)).values
    assert graph.get_state(run_config(thread_id=keep)).values
    # nhật ký vận hành giữ lại làm số liệu nhưng không còn gắn với hội thoại
    logs = rows(engine, QueryLog)
    assert len(logs) == 2 and sorted(str(x.session_id) for x in logs) == sorted([keep, "None"])
    assert client.delete(f"/conversations/{sid}").status_code == 404  # xóa lần hai


def test_xoa_hoi_thoai_giu_hang_doi_leo_thang() -> None:
    # câu không đủ căn cứ để có dòng escalations
    client, engine = make_client(
        [intake_json(MIN_WAGE), search(MIN_WAGE), happy()[2], grade_json("incorrect", "lạc")],
        max_iterations=1,
    )
    sign_up(client)
    sid = ask(client).json()["session_id"]
    assert len(rows(engine, Escalation)) == 1
    assert client.delete(f"/conversations/{sid}").status_code == 204
    assert len(rows(engine, Escalation)) == 1


def test_rate_limit_dem_theo_tai_khoan_khong_ne_duoc_bang_doi_session_id() -> None:
    client, _ = make_client(
        [*happy(), *happy()], limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0)
    )
    sign_up(client, "a@example.com")
    other = sign_up(another_client(client), "b@example.com")
    assert ask(client, session_id="moi-1").status_code == 200
    r = ask(client, session_id="moi-2")  # đổi session_id vẫn là cùng tài khoản
    assert r.status_code == 429 and r.headers["retry-after"] == "30"
    assert ask(other, session_id="moi-3").status_code == 200  # tài khoản khác không bị ảnh hưởng


def test_tai_khoan_het_luot_khong_chan_khach_cung_ip() -> None:
    # Hạn mức riêng của một tài khoản hết thì người khác cùng IP vẫn hỏi được
    client, _ = make_client(
        [*happy(), *happy()],
        limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0),
        ip_limiter=MemoryRateLimiter(10, 60, clock=lambda: 30.0),
    )
    guest = another_client(client)
    sign_up(client, "a@example.com")
    assert ask(client, session_id="tk-1").status_code == 200
    assert ask(client, session_id="tk-2").status_code == 429
    assert ask(guest, session_id="khach-1").status_code == 200


def test_han_muc_tong_moi_ip_tinh_ca_khach_lan_tai_khoan() -> None:
    # Review #132 B6: một IP có hạn mức tổng; câu hỏi của tài khoản cũng trừ vào đó
    client, _ = make_client(
        [*happy(), *happy(), *happy()],
        limiter=MemoryRateLimiter(10, 60, clock=lambda: 30.0),
        ip_limiter=MemoryRateLimiter(2, 60, clock=lambda: 30.0),
    )
    guest = another_client(client)
    sign_up(client, "a@example.com")
    assert ask(client, session_id="tk-1").status_code == 200
    assert ask(guest, session_id="khach-1").status_code == 200
    # Hai câu đã dùng hết hạn mức của IP: cả khách lẫn tài khoản đều bị chặn
    assert ask(guest, session_id="khach-2").status_code == 429
    assert ask(client, session_id="tk-2").status_code == 429


def test_make_title_gop_khoang_trang_va_cat_o_gioi_han() -> None:
    assert make_title("  Làm   thêm\ngiờ  ") == "Làm thêm giờ"
    long = make_title("từ " * 100)
    assert len(long) <= TITLE_MAX_CHARS and long.endswith("…")


def test_ghi_lich_su_loi_khong_lam_hong_cau_tra_loi() -> None:
    broken = create_engine("sqlite://")  # không có bảng nào
    answer = Answer(session_id="s", outcome="answered", final_answer="x")

    class User:
        id = 1

    record_turn(broken, User(), "s", "câu hỏi", answer)  # chỉ log cảnh báo, không ném lỗi
    record_turn(None, User(), "s", "câu hỏi", answer)
    record_turn(broken, None, "s", "câu hỏi", answer)


# --- quyền sở hữu với thread chưa có dòng sessions ---


def test_nguoi_dang_nhap_khong_resume_duoc_phien_dang_cho_cua_khach() -> None:
    client, engine = make_client(hitl_replies(), max_iterations=1, hitl_enabled=True)
    guest = another_client(client)
    paused = ask(guest, session_id="khach-dang-cho").json()
    assert paused["awaiting_reply"] is True  # phiên của khách chưa có dòng sessions
    sign_up(client)
    r = client.post("/resume", json={"session_id": "khach-dang-cho", "reply": "Hà Nội"})
    assert r.status_code == 404
    # khách vẫn tiếp tục được phiên của mình
    assert (
        guest.post("/resume", json={"session_id": "khach-dang-cho", "reply": "Hà Nội"}).status_code
        == 200
    )


def test_nguoi_dang_nhap_khong_chiem_thread_da_co_checkpoint_ma_chua_co_dong_sessions() -> None:
    client, engine = make_client(
        [*hitl_replies()[:4], *happy()], max_iterations=1, hitl_enabled=True
    )
    guest = another_client(client)
    assert ask(guest, "Câu riêng của khách", session_id="khach-do-dang").json()["awaiting_reply"]
    sign_up(client)
    for path in ("/invoke", "/stream"):
        r = ask(client, "Chen vào", session_id="khach-do-dang", path=path)
        assert r.status_code == 404
    # Không tạo dòng nào cho người chen ngang; dòng duy nhất là của chính khách (không có user_id),
    # tạo khi câu dừng ở hỏi lại được ghi nhật ký
    assert [r.user_id for r in rows(engine, Conversation)] == [None]


def test_nguoi_dang_nhap_khong_chiem_thread_cua_luot_danh_gia() -> None:
    client, engine = make_client(happy())
    # make agent-dev chạy graph thẳng trên thread riêng, không qua API nên không có dòng sessions
    graph = client.app.state.runtime.graph()
    run_question(graph, "Câu hỏi của bộ đánh giá", thread_id="agent-20261030-q1-01")
    sign_up(client)
    assert ask(client, session_id="agent-20261030-q1-01").status_code == 404
    assert rows(engine, Conversation) == []


def test_id_moi_hoan_toan_van_tao_hoi_thoai_binh_thuong() -> None:
    client, _ = make_client(happy())
    sign_up(client)
    assert ask(client, session_id="id-moi-chua-ai-dung").status_code == 200
    assert client.get("/conversations").json()["total"] == 1


def test_doi_ten_hoi_thoai_giu_thu_tu_va_ten_moi_khong_bi_ghi_de() -> None:
    client, engine = make_client([*happy(), *happy(), *happy()])
    sign_up(client)
    first = ask(client, "Câu hỏi thứ nhất").json()["session_id"]
    second = ask(client, "Câu hỏi thứ hai").json()["session_id"]
    # Đẩy hội thoại đầu về quá khứ: đổi tên mà chạm `updated_at` (onupdate=now) là lộ ngay
    old = datetime(2026, 1, 1, 8, 0)
    with Session(engine) as db:
        db.execute(
            update(Conversation).where(Conversation.session_id == first).values(updated_at=old)
        )
        db.commit()

    r = client.patch(f"/conversations/{first}", json={"title": "  Lương   tối thiểu  "})
    assert r.status_code == 200 and r.json()["title"] == "Lương tối thiểu"
    assert r.json()["updated_at"] == old.isoformat()
    items = client.get("/conversations").json()["items"]
    assert [i["id"] for i in items] == [second, first]  # đổi tên không đẩy lên đầu
    # hỏi tiếp không ghi đè tên đã đổi
    ask(client, "Hỏi tiếp", session_id=first)
    assert client.get(f"/conversations/{first}").json()["title"] == "Lương tối thiểu"


def test_doi_ten_kiem_dau_vao_va_quyen_so_huu() -> None:
    alice, _ = make_client(happy())
    sign_up(alice, "alice@example.com")
    sid = ask(alice).json()["session_id"]
    for bad in ("", "   ", "x" * (TITLE_MAX_CHARS + 1)):
        assert alice.patch(f"/conversations/{sid}", json={"title": bad}).status_code == 422
    assert alice.patch(f"/conversations/{sid}", json={"title": "a", "x": 1}).status_code == 422
    assert alice.patch("/conversations/khong-co", json={"title": "a"}).status_code == 404
    bob = sign_up(another_client(alice), "bob@example.com")
    assert bob.patch(f"/conversations/{sid}", json={"title": "chiếm"}).status_code == 404
    assert (
        another_client(alice).patch(f"/conversations/{sid}", json={"title": "a"}).status_code == 401
    )
    assert alice.get(f"/conversations/{sid}").json()["title"] == MIN_WAGE
