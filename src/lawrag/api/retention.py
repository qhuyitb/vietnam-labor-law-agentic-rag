"""Dọn dữ liệu quá hạn lưu (`make purge-old`, review #129 vòng 2).

Câu hỏi của người dùng hay kèm chuyện riêng (tên công ty, mức lương, vụ việc), nên chữ không được giữ
vô hạn. Quá `RETENTION_DAYS` ngày thì:

- `query_logs`: xóa **chữ** (câu hỏi, câu hỏi lại, câu bổ sung, câu trả lời), giữ **số đo** (outcome,
  lỗi, độ trễ, token, số lượt tool, ngày). Số liệu báo cáo lấy từ bảng này (CLAUDE.md) nên không xóa
  cả dòng.
- `escalations`: xóa dòng (hàng đợi vận hành, quá hạn là cũ).
- Hội thoại của khách (không có `user_id`) và hội thoại dở của tài khoản (chưa có tiêu đề): xóa
  checkpoint và dòng `sessions`; `query_logs` của chúng tách khỏi hội thoại.
- `site_feedback.email` của khách: xóa email, giữ nội dung góp ý.

Lúc khởi động còn xóa đăng ký tạm quá hạn link xác minh (`auth.purge_pending`, tính theo giờ, không
theo `RETENTION_DAYS`).

Lịch sử hội thoại của tài khoản (`messages`, checkpoint) không bị dọn: đó là tính năng người dùng tự
xem và tự xóa (hội thoại, hoặc cả tài khoản bằng `DELETE /auth/me`).

Chạy lại nhiều lần vẫn an toàn: chỉ đụng dòng còn chữ. Mặc định chỉ đếm (`apply=False`).

API tự dọn mỗi lần khởi động (`purge_in_background`, review #129 ngày 21/11, cách a): giao diện hứa chữ
chỉ giữ tối đa `RETENTION_DAYS` ngày, nên không được phụ thuộc vào việc có người nhớ chạy lệnh. Chạy
nền, không chặn khởi động; lỗi (PostgreSQL chưa lên...) chỉ log. `make purge-old` vẫn dùng để đếm hoặc
dọn tay giữa hai lần khởi động.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, and_, delete, func, or_, select, update
from sqlalchemy.orm import Session

from lawrag.api.auth import purge_pending
from lawrag.api.deps import utcnow
from lawrag.storage.models import Escalation, Message, QueryLog, SiteFeedback
from lawrag.storage.models import Session as Conversation

log = logging.getLogger(__name__)

CHUNK = 500


@dataclass(frozen=True)
class PurgeReport:
    days: int
    cutoff: datetime
    applied: bool
    query_logs: int
    escalations: int
    guest_sessions: int
    unfinished_sessions: int
    guest_feedback_emails: int

    def lines(self) -> list[str]:
        verb = "đã dọn" if self.applied else "sẽ dọn"
        return [
            f"hạn lưu {self.days} ngày (dữ liệu trước {self.cutoff:%d/%m/%Y %H:%M} UTC), "
            + ("ĐÃ ÁP DỤNG" if self.applied else "chỉ đếm, thêm --apply để dọn"),
            f"  query_logs: {verb} chữ ở {self.query_logs} dòng (giữ số đo)",
            f"  escalations: {verb} {self.escalations} dòng",
            f"  hội thoại của khách (checkpoint và dòng sessions): {verb} {self.guest_sessions}",
            f"  hội thoại dở của tài khoản (chưa có tiêu đề): {verb} {self.unfinished_sessions}",
            f"  email trong góp ý của khách: {verb} {self.guest_feedback_emails}",
        ]


def _has_text() -> Any:
    return or_(
        QueryLog.question != "",
        QueryLog.standalone_question.is_not(None),
        QueryLog.clarify_question.is_not(None),
        QueryLog.reply.is_not(None),
        QueryLog.answer.is_not(None),
    )


def _chunks(ids: Sequence[str]) -> Iterator[Sequence[str]]:
    for i in range(0, len(ids), CHUNK):
        yield ids[i : i + CHUNK]


def purge_old(
    engine: Engine,
    checkpointer: Callable[[], Any] | None,
    *,
    days: int,
    apply: bool = False,
    now: datetime | None = None,
) -> PurgeReport:
    """Đếm (hoặc, khi `apply`, dọn) dữ liệu quá `days` ngày. `checkpointer` là hàm trả checkpointer
    của graph, chỉ gọi khi `apply` có hội thoại cần xóa checkpoint."""
    if days < 1:
        raise ValueError("số ngày lưu phải từ 1 trở lên")
    cutoff = (now or utcnow()) - timedelta(days=days)
    stale = Conversation.updated_at < cutoff
    guests = and_(Conversation.user_id.is_(None), stale)
    unfinished = and_(Conversation.user_id.is_not(None), Conversation.title.is_(None), stale)
    old_logs = and_(QueryLog.created_at < cutoff, _has_text())
    old_escalations = func.coalesce(Escalation.last_seen_at, Escalation.created_at) < cutoff
    old_emails = and_(
        SiteFeedback.user_id.is_(None),
        SiteFeedback.email.is_not(None),
        SiteFeedback.created_at < cutoff,
    )

    with Session(engine) as db:
        guest_ids = list(db.scalars(select(Conversation.session_id).where(guests)))
        unfinished_ids = list(db.scalars(select(Conversation.session_id).where(unfinished)))
        report = PurgeReport(
            days=days,
            cutoff=cutoff,
            applied=apply,
            query_logs=db.scalar(select(func.count()).select_from(QueryLog).where(old_logs)) or 0,
            escalations=db.scalar(
                select(func.count()).select_from(Escalation).where(old_escalations)
            )
            or 0,
            guest_sessions=len(guest_ids),
            unfinished_sessions=len(unfinished_ids),
            guest_feedback_emails=db.scalar(
                select(func.count()).select_from(SiteFeedback).where(old_emails)
            )
            or 0,
        )
    if not apply:
        return report

    session_ids = [*guest_ids, *unfinished_ids]
    if session_ids:
        # Checkpoint trước (như xóa hội thoại): lỗi thì chưa mất dòng nào, chạy lại được
        saver = checkpointer() if checkpointer else None
        if saver is None:
            raise ValueError("cần checkpointer để xóa checkpoint của hội thoại quá hạn")
        for session_id in session_ids:
            saver.delete_thread(session_id)
    with Session(engine) as db:
        for chunk in _chunks(session_ids):
            db.execute(
                update(QueryLog).where(QueryLog.session_id.in_(chunk)).values(session_id=None)
            )
            db.execute(delete(Message).where(Message.session_id.in_(chunk)))
            db.execute(delete(Conversation).where(Conversation.session_id.in_(chunk)))
        db.execute(
            update(QueryLog)
            .where(old_logs)
            .values(
                question="",
                standalone_question=None,
                clarify_question=None,
                reply=None,
                answer=None,
            )
        )
        db.execute(delete(Escalation).where(old_escalations))
        db.execute(update(SiteFeedback).where(old_emails).values(email=None))
        db.commit()
    log.info("đã dọn dữ liệu quá %d ngày: %s", days, report)
    return report


def purge_in_background(
    engine: Engine,
    checkpointer: Callable[[], Any] | None,
    *,
    days: int,
    pending_ttl_hours: int | None = None,
) -> threading.Thread:
    """Dọn thật (`apply=True`) dữ liệu quá `days` ngày, và đăng ký tạm quá `pending_ttl_hours` giờ, trong một thread nền, gọi lúc API khởi động.
    Nhiều bản sao cùng chạy vẫn an toàn vì `purge_old` chỉ đụng dòng còn chữ."""

    def run() -> None:
        if pending_ttl_hours is not None:
            try:
                with Session(engine) as db:
                    purge_pending(db, pending_ttl_hours)
                    db.commit()
            except Exception:
                log.warning("xóa đăng ký tạm quá hạn lúc khởi động lỗi, bỏ qua", exc_info=True)
        try:
            purge_old(engine, checkpointer, days=days, apply=True)
        except Exception:
            log.warning("tự dọn dữ liệu quá hạn lúc khởi động lỗi, bỏ qua", exc_info=True)

    thread = threading.Thread(target=run, name="purge-old", daemon=True)
    thread.start()
    return thread
