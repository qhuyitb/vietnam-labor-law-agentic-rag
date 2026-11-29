"""Hạn mức khách theo cookie khách (#159): 429 `guest_quota`, cookie, header số lượt còn lại, câu trả
lời cho câu hỏi lại được miễn, lượt lỗi được hoàn, `/resume` không tính."""

from __future__ import annotations

from sqlalchemy.orm import Session
from tests.agent.fakes import intake_json
from tests.agent.test_agent_graph import MIN_WAGE
from tests.api.helpers import another_client, make_client, sse_events
from tests.api.test_chat import _down_graph, hitl_replies

from lawrag.api.chat import GUEST_ID_RE, GUEST_QUOTA_HEADER, answers_clarify
from lawrag.api.ratelimit import MemoryRateLimiter
from lawrag.storage.models import QueryLog
from lawrag.storage.models import Session as SessionRow

COOKIE = "lawrag_guest"


def clarify(question: str = "Tôi bị đuổi việc?") -> list:
    """Một lượt graph chỉ gồm intake hỏi lại: rẻ nhất để đếm nhiều câu hỏi."""
    return [
        intake_json(question, "clarify", clarify_question="Bạn bị sa thải hay hết hạn hợp đồng?")
    ]


def quota_client(replies: list, limit: int = 5, **kw):
    return make_client(replies, guest_limiter=MemoryRateLimiter(limit, 86400), **kw)


def test_khach_hoi_cau_thu_sau_thi_429_guest_quota() -> None:
    client, _ = quota_client(clarify() * 6)
    remaining = []
    for _ in range(5):
        r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
        assert r.status_code == 200
        remaining.append(r.headers[GUEST_QUOTA_HEADER])
    assert remaining == ["4", "3", "2", "1", "0"]
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 429
    body = r.json()
    assert body["code"] == "guest_quota" and "Đăng nhập" in body["detail"]
    assert body["retry_after_s"] > 0 and r.headers["Retry-After"]


def test_cookie_khach_duoc_cap_va_moi_cookie_mot_bo_dem() -> None:
    client, _ = quota_client(clarify() * 3, limit=1)
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    guest_id = r.cookies[COOKIE]
    assert GUEST_ID_RE.match(guest_id)
    assert "httponly" in r.headers["set-cookie"].lower()
    # Cùng cookie: hết lượt, không được cấp cookie mới
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 429 and r.json()["code"] == "guest_quota"
    # Trình duyệt khác (cookie khác) cùng IP: bộ đếm riêng
    other = another_client(client)
    assert other.post("/invoke", json={"question": "Tôi bị đuổi việc?"}).status_code == 200


def test_cookie_sai_dinh_dang_thi_cap_cookie_moi() -> None:
    client, _ = quota_client(clarify())
    client.cookies.set(COOKIE, "khong-hop-le")
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 200
    assert GUEST_ID_RE.match(r.cookies[COOKIE])


def test_tai_khoan_khong_bi_han_muc_khach() -> None:
    client, _ = quota_client(clarify() * 3, limit=1)
    r = client.post("/auth/register", json={"email": "a@example.com", "password": "mat-khau-dai-1"})
    assert r.status_code in (200, 201), r.text
    for _ in range(3):
        r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
        assert r.status_code == 200
        assert GUEST_QUOTA_HEADER not in r.headers


def test_tat_han_muc_khach_bang_0() -> None:
    client, _ = quota_client(
        clarify() * 3, limit=1, settings_overrides={"guest_quota_questions": 0}
    )
    for _ in range(3):
        r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
        assert r.status_code == 200 and GUEST_QUOTA_HEADER not in r.headers


def test_cau_tra_loi_cau_hoi_lai_duoc_mien() -> None:
    """Hỏi → `clarify` (không dừng chờ) → gửi câu làm rõ trong cùng phiên: không trừ. Câu ở phiên
    khác vẫn trừ như thường."""
    client, _ = quota_client(clarify() * 4, limit=2)
    first = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert first.json()["outcome"] == "clarify" and first.headers[GUEST_QUOTA_HEADER] == "1"
    session = first.json()["session_id"]
    reply = client.post("/invoke", json={"question": "Bị sa thải", "session_id": session})
    assert reply.status_code == 200 and GUEST_QUOTA_HEADER not in reply.headers  # được miễn
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})  # phiên mới: trừ
    assert r.status_code == 200 and r.headers[GUEST_QUOTA_HEADER] == "0"
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 429 and r.json()["code"] == "guest_quota"


def test_chi_mien_khi_luot_gan_nhat_cua_phien_la_hoi_lai_khong_cho() -> None:
    """Mỗi lần hỏi lại miễn đúng một câu: câu được miễn ghi dòng mới, dòng đó thành lượt gần nhất."""
    client, engine = make_client([])
    runtime = client.app.state.runtime

    def add(session: str, outcome: str | None, awaiting: bool = False) -> None:
        with Session(engine) as db:
            db.add(SessionRow(session_id=session))
            db.flush()
            db.add(QueryLog(session_id=session, question="q", outcome=outcome, awaiting=awaiting))
            db.commit()

    add("s-hoi-lai", "clarify")
    assert answers_clarify(runtime, "s-hoi-lai")
    with Session(engine) as db:  # câu được miễn đã chạy xong, ghi dòng `answered` mới
        db.add(QueryLog(session_id="s-hoi-lai", question="q2", outcome="answered"))
        db.commit()
    assert not answers_clarify(runtime, "s-hoi-lai")
    add("s-cho", "clarify", awaiting=True)  # đang dừng chờ: câu bổ sung đi /resume, không qua đây
    assert not answers_clarify(runtime, "s-cho")
    add("s-tra-loi", "answered")
    assert not answers_clarify(runtime, "s-tra-loi")
    assert not answers_clarify(runtime, "s-khong-co")
    assert not answers_clarify(runtime, None)


def test_resume_khong_tinh_luot() -> None:
    client, _ = quota_client(
        [*hitl_replies(), *clarify()], limit=2, max_iterations=1, hitl_enabled=True
    )
    paused = client.post("/invoke", json={"question": MIN_WAGE})
    assert paused.json()["awaiting_reply"] is True and paused.headers[GUEST_QUOTA_HEADER] == "1"
    session = paused.json()["session_id"]
    r = client.post("/resume", json={"session_id": session, "reply": "Hà Nội"})
    assert r.status_code == 200 and GUEST_QUOTA_HEADER not in r.headers
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 200 and r.headers[GUEST_QUOTA_HEADER] == "0"


def test_luot_loi_duoc_hoan() -> None:
    """LLM sập: 503, khách không mất lượt (hạn mức 1 mà hỏi lại vẫn ra 503, không phải 429)."""
    client, _ = make_client(graph_factory=_down_graph, guest_limiter=MemoryRateLimiter(1, 86400))
    for _ in range(3):
        assert client.post("/invoke", json={"question": MIN_WAGE}).status_code == 503
    for _ in range(2):
        r = client.post("/stream", json={"question": MIN_WAGE})
        assert r.status_code == 200 and sse_events(r.text)[-1][0] == "error"


def test_stream_tra_header_va_cookie_khach() -> None:
    client, _ = quota_client(clarify())
    r = client.post("/stream", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 200 and r.headers[GUEST_QUOTA_HEADER] == "4"
    assert GUEST_ID_RE.match(r.cookies[COOKIE])
    assert sse_events(r.text)[-1][0] == "result"


def test_bi_tran_ip_chan_thi_khong_mat_luot_khach() -> None:
    guest = MemoryRateLimiter(2, 86400)
    client, _ = make_client(
        clarify() * 2,
        guest_limiter=guest,
        ip_limiter=MemoryRateLimiter(1, 60, clock=lambda: 30.0),
    )
    first = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert first.headers[GUEST_QUOTA_HEADER] == "1"
    r = client.post("/invoke", json={"question": "Tôi bị đuổi việc?"})
    assert r.status_code == 429 and r.json()["code"] is None  # trần IP, không phải hết lượt khách
    # Lượt khách trừ trước khi trần IP chặn đã được hoàn: khách vẫn còn đúng 1 lượt
    assert guest.hit(f"g:{first.cookies[COOKIE]}").remaining == 0
