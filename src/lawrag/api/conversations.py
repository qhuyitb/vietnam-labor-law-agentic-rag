"""Hội thoại của tài khoản: kiểm quyền sở hữu, ghi lịch sử, liệt kê, đọc, xóa.

Hội thoại là một dòng `sessions`, `session_id` cũng là `thread_id` của checkpointer. Khách không có
`user_id` và không có lịch sử trong cơ sở dữ liệu. Hội thoại của tài khoản chỉ chủ tài khoản dùng
được: người khác, kể cả khách, gửi `session_id` đó đều nhận 404 (không lộ là hội thoại có tồn tại).
Vì vậy đăng nhập hay đăng xuất thì giao diện phải bắt đầu hội thoại mới.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from lawrag.api.auth import AuthUser, CurrentUser
from lawrag.api.deps import runtime_of, utcnow
from lawrag.api.feedback import AnswerFeedbackOut, feedback_out
from lawrag.api.runtime import Runtime, ServiceError, raise_mapped
from lawrag.api.schemas import Answer
from lawrag.storage.models import AnswerFeedback, Message, QueryLog
from lawrag.storage.models import Session as Conversation

log = logging.getLogger(__name__)

TITLE_MAX_CHARS = 80

router = APIRouter(prefix="/conversations", tags=["conversations"])


def not_found() -> ServiceError:
    return ServiceError(404, "không tìm thấy hội thoại")


def make_title(question: str) -> str:
    """Câu hỏi đầu tiên làm tên hội thoại: gộp khoảng trắng, cắt ở `TITLE_MAX_CHARS` ký tự."""
    text = " ".join(question.split())
    return text if len(text) <= TITLE_MAX_CHARS else text[: TITLE_MAX_CHARS - 1].rstrip() + "…"


def _thread_exists(runtime: Runtime, session_id: str) -> bool:
    config = {"configurable": {"thread_id": session_id, "checkpoint_ns": ""}}
    return runtime.checkpointer().get_tuple(config) is not None


def claim_session(
    runtime: Runtime, session_id: str, user: AuthUser | None, *, create: bool
) -> None:
    """Cho phép `user` (None là khách) dùng `session_id`, hoặc 404 nếu không được.

    - Có dòng `sessions`: chỉ chủ của dòng dùng được (khách là chủ của dòng không có `user_id`).
    - Chưa có dòng, là khách: cho qua. Id của khách là bí mật của người cầm nó; dòng của khách
      (không có `user_id`) do `query_logs` tạo khi ghi nhật ký câu hỏi, kể cả câu dừng ở hỏi lại hay
      câu chạy lỗi, nên tài khoản không giành được phiên của khách đã ghi nhật ký.
    - Chưa có dòng, là tài khoản: chỉ được **mở hội thoại mới** (`create`, tức `/invoke`, `/stream`)
      bằng id chưa có checkpoint, và tạo luôn dòng mang `user_id` để người khác không giành được.
      Id đã có checkpoint mà chưa có dòng là phiên dở của khách hoặc thread của lượt đánh giá; nhận
      nó thì kế thừa lịch sử hội thoại của người khác. `/resume` không bao giờ tạo hội thoại: hội
      thoại đang chờ của tài khoản luôn có dòng (tạo ở câu hỏi đầu)."""
    owner = user.id if user else None
    try:
        with Session(runtime.engine) as db:
            row = db.get(Conversation, session_id)
            if row is None:
                if user is None:
                    return
                if not create or _thread_exists(runtime, session_id):
                    raise not_found()
                db.add(Conversation(session_id=session_id, user_id=owner))
                try:
                    db.commit()
                    return
                except IntegrityError:  # một request khác vừa tạo cùng id
                    db.rollback()
                    row = db.get(Conversation, session_id)
            if row is None or row.user_id != owner:
                raise not_found()
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


def record_turn(
    engine: Engine | None, user: AuthUser | None, session_id: str, text: str, answer: Answer
) -> None:
    """Ghi lượt người dùng và lượt trả lời của hội thoại thuộc tài khoản. Khách thì bỏ qua. Lỗi ghi
    chỉ log, không làm mất câu trả lời của người dùng."""
    if engine is None or user is None:
        return
    try:
        with Session(engine) as db:
            row = db.get(Conversation, session_id)
            if row is None or row.user_id != user.id:
                return
            if not row.title:
                row.title = make_title(text)
            row.updated_at = utcnow()
            db.add(Message(session_id=session_id, role="user", content=text))
            db.add(
                Message(
                    session_id=session_id,
                    role="assistant",
                    content=answer.final_answer or "",
                    answer=answer.model_dump_json(),
                )
            )
            db.commit()
    except Exception:
        log.warning("không ghi được lịch sử hội thoại", exc_info=True)


def record_failed_turn(
    engine: Engine | None, user: AuthUser | None, session_id: str, text: str
) -> None:
    """Câu hỏi chạy lỗi (LLM tắt, lỗi giữa chừng): vẫn ghi lượt người dùng và đặt tên hội thoại nếu
    chưa có, để người dùng thấy lại câu đã hỏi và hỏi lại ngay trong hội thoại đó. Không có lượt trả
    lời; giao diện hiện lượt này là "chưa có câu trả lời". Khách thì bỏ qua (khách không có lịch sử).
    Lỗi ghi chỉ log, để người dùng vẫn nhận đúng lỗi gốc."""
    if engine is None or user is None:
        return
    try:
        with Session(engine) as db:
            row = db.get(Conversation, session_id)
            if row is None or row.user_id != user.id:
                return
            if not row.title:
                row.title = make_title(text)
            row.updated_at = utcnow()
            db.add(Message(session_id=session_id, role="user", content=text))
            db.commit()
    except Exception:
        log.warning("không ghi được lượt hỏi bị lỗi", exc_info=True)


def is_run_failure(exc: BaseException) -> bool:
    """Lỗi khi chạy Agent (hạ tầng, lỗi code), khác với từ chối yêu cầu (409 phiên không chờ...).
    Chỉ lỗi chạy mới ghi lượt hỏi vào lịch sử."""
    return not (isinstance(exc, ServiceError) and exc.status < 500)


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    # Đúng như API đã trả cho lượt này (trích dẫn, cảnh báo, awaiting_reply...); None với lượt người dùng
    answer: Answer | None
    # Đánh giá chủ hội thoại đã gửi cho lượt trả lời này (nếu có)
    feedback: AnswerFeedbackOut | None = None
    created_at: datetime


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationPage(BaseModel):
    items: list[ConversationSummary]
    total: int
    page: int
    page_size: int


class ConversationDetail(ConversationSummary):
    messages: list[MessageOut]


def _summary(row: Conversation) -> ConversationSummary:
    return ConversationSummary(
        id=row.session_id,
        title=row.title or "",
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _answer_of(raw: str | None) -> Answer | None:
    if not raw:
        return None
    try:
        return Answer.model_validate_json(raw)
    except ValueError:  # schema Answer đã đổi từ lúc ghi
        return None


@router.get("", response_model=ConversationPage)
def list_conversations(
    request: Request,
    user: CurrentUser,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> ConversationPage:
    """Hội thoại của tài khoản, mới cập nhật nhất trước. Hội thoại chưa có lượt nào được trả lời
    (chưa có tên) không hiện."""
    mine = select(Conversation).where(
        Conversation.user_id == user.id, Conversation.title.is_not(None)
    )
    try:
        with Session(runtime_of(request).engine) as db:
            total = db.scalar(select(func.count()).select_from(mine.subquery())) or 0
            rows = db.scalars(
                mine.order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
            items = [_summary(r) for r in rows]
    except Exception as exc:
        raise_mapped(exc)
    return ConversationPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/{session_id}", response_model=ConversationDetail)
def get_conversation(session_id: str, request: Request, user: CurrentUser) -> ConversationDetail:
    """Toàn bộ lượt hỏi và trả lời của một hội thoại. Lượt trả lời cuối có `awaiting_reply: true`
    thì hội thoại đang chờ người dùng bổ sung, gửi câu trả lời vào `/resume`."""
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(Conversation, session_id)
            if row is None or row.user_id != user.id or row.title is None:
                raise not_found()
            messages = db.scalars(
                select(Message).where(Message.session_id == session_id).order_by(Message.id)
            ).all()
            answers = [_answer_of(m.answer) for m in messages]
            ids = [a.answer_id for a in answers if a and a.answer_id is not None]
            ratings = (
                {
                    f.query_log_id: feedback_out(f)
                    for f in db.scalars(
                        select(AnswerFeedback).where(AnswerFeedback.query_log_id.in_(ids))
                    )
                }
                if ids
                else {}
            )
            return ConversationDetail(
                **_summary(row).model_dump(),
                messages=[
                    MessageOut(
                        id=m.id,
                        role=m.role,
                        content=m.content,
                        answer=a,
                        feedback=ratings.get(a.answer_id) if a and a.answer_id else None,
                        created_at=m.created_at,
                    )
                    for m, a in zip(messages, answers, strict=True)
                ],
            )
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


class RenameRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=TITLE_MAX_CHARS)


@router.patch("/{session_id}", response_model=ConversationSummary)
def rename_conversation(
    session_id: str, body: RenameRequest, request: Request, user: CurrentUser
) -> ConversationSummary:
    """Đổi tên hội thoại. Không đổi `updated_at`: đổi tên không đẩy hội thoại lên đầu danh sách.
    Tên toàn khoảng trắng trả 422 như tên rỗng."""
    title = " ".join(body.title.split())
    if not title:
        raise ServiceError(422, "tên hội thoại không được để trống")
    try:
        with Session(runtime_of(request).engine) as db:
            row = db.get(Conversation, session_id)
            if row is None or row.user_id != user.id or row.title is None:
                raise not_found()
            # Ghi rõ `updated_at` giữ nguyên, nếu không `onupdate=now()` của cột sẽ đặt lại giờ
            db.execute(
                update(Conversation)
                .where(Conversation.session_id == session_id)
                .values(title=title, updated_at=Conversation.updated_at)
            )
            db.commit()
            db.refresh(row)
            return _summary(row)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)


def delete_conversation_data(runtime: Runtime, session_id: str) -> None:
    """Xóa một hội thoại: checkpoint, các lượt hỏi đáp và dòng hội thoại. `query_logs` và đánh giá
    còn lại làm số liệu nhưng tách khỏi hội thoại và tài khoản. Không kiểm quyền sở hữu: người gọi
    (xóa một hội thoại, tự xóa tài khoản) đã kiểm."""
    # Checkpoint trước: lỗi ở đây thì chưa mất gì và xóa lại được. Xóa dòng trước mà checkpoint còn
    # thì ai tạo lại cùng id sẽ nhận lại ngữ cảnh cũ.
    runtime.checkpointer().delete_thread(session_id)
    with Session(runtime.engine) as db:
        # Đánh giá còn lại làm số liệu nhưng không lần ngược ra tài khoản được nữa
        logs = select(QueryLog.id).where(QueryLog.session_id == session_id)
        db.execute(
            update(AnswerFeedback).where(AnswerFeedback.query_log_id.in_(logs)).values(user_id=None)
        )
        db.execute(
            update(QueryLog).where(QueryLog.session_id == session_id).values(session_id=None)
        )
        db.execute(delete(Message).where(Message.session_id == session_id))
        db.execute(delete(Conversation).where(Conversation.session_id == session_id))
        db.commit()


@router.delete("/{session_id}", status_code=204)
def delete_conversation(session_id: str, request: Request, user: CurrentUser) -> Response:
    """Xóa hội thoại: các lượt hỏi đáp, checkpoint của graph và dòng hội thoại.

    `query_logs` giữ lại làm số liệu vận hành nhưng tách khỏi hội thoại (`session_id` về NULL), nên
    không còn lần ngược ra tài khoản; `escalations` cũng giữ. Hai bảng này vẫn chứa chữ của câu hỏi."""
    runtime = runtime_of(request)
    try:
        with Session(runtime.engine) as db:
            row = db.get(Conversation, session_id)
            if row is None or row.user_id != user.id:
                raise not_found()
        delete_conversation_data(runtime, session_id)
    except ServiceError:
        raise
    except Exception as exc:
        raise_mapped(exc)
    return Response(status_code=204)
