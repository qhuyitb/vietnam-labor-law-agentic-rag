"""Nội dung các email gửi cho người dùng (bản chữ trơn và bản HTML).

Mọi chữ do người dùng nhập (tên hiển thị, nội dung góp ý) đều qua `html.escape` trước khi đặt vào bản
HTML. Mail không chứa mật khẩu; ngoài link một lần chỉ có thông tin người nhận đã biết (tên hiển thị,
email, ngày tạo tài khoản, thời điểm yêu cầu).
"""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from urllib.parse import quote
from zoneinfo import ZoneInfo

from lawrag.api.mailer import Mail

SITE_NAME = "Hỏi đáp pháp luật lao động"
AUTO_NOTE = (
    "Mail gửi tự động, vui lòng không trả lời. Thêm địa chỉ gửi vào danh bạ để mail sau không rơi "
    "vào thư mục Spam."
)
VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FEEDBACK_KINDS = {
    "bug": "Báo lỗi",
    "feature": "Đề xuất tính năng",
    "missing_document": "Thiếu văn bản",
    "other": "Khác",
}
# Nội dung góp ý dài thì chỉ trích phần đầu trong mail xác nhận
FEEDBACK_EXCERPT_CHARS = 500


def _link(base_url: str, path: str, token: str) -> str:
    return f"{base_url.rstrip('/')}{path}?token={quote(token)}"


def _vn_time(at: datetime) -> str:
    """Giờ Việt Nam dạng 07/12/2026 15:56:36; `at` không kèm múi giờ là UTC như cột trong bảng."""
    if at.tzinfo is None:
        at = at.replace(tzinfo=UTC)
    return at.astimezone(VN_TZ).strftime("%d/%m/%Y %H:%M:%S")


def _html(title: str, body: str) -> str:
    """Khung chung: dải tên trang, nội dung, chân mail. Style viết inline vì nhiều trình đọc mail bỏ
    thẻ <style>; tên trang là chữ, không dùng ảnh vì ảnh hay bị chặn."""
    return (
        '<div style="font-family:Segoe UI,Roboto,Arial,sans-serif;font-size:15px;line-height:1.55;'
        "color:#0f172a;background:#ffffff;max-width:560px;margin:0 auto;border:1px solid #e2e8f0;"
        'border-radius:8px">'
        '<div style="background:#1e3a8a;color:#ffffff;padding:16px 24px;font-size:17px;'
        f'font-weight:700;border-radius:7px 7px 0 0">{SITE_NAME}</div>'
        '<div style="padding:24px 24px 12px">'
        f'<h1 style="font-size:18px;margin:0 0 16px;color:#1e3a8a">{escape(title)}</h1>{body}</div>'
        '<div style="padding:14px 24px;border-top:1px solid #e2e8f0;color:#64748b;font-size:13px">'
        f"{AUTO_NOTE}</div></div>"
    )


def _paragraph(html: str) -> str:
    return f'<p style="margin:0 0 12px">{html}</p>'


def _link_mail(
    *,
    to: str,
    subject: str,
    title: str,
    greeting: str,
    intro: str,
    info_title: str,
    info: list[tuple[str, str]],
    button: str,
    link: str,
    note: str,
) -> Mail:
    """Mail có link một lần: lời chào, khối thông tin, nút kèm link dự phòng, ghi chú hạn dùng."""
    info_text = "\n".join(f"- {k}: {v}" for k, v in info)
    info_html = "".join(f"<br>{escape(k)}: <strong>{escape(v)}</strong>" for k, v in info)
    href = escape(link)
    body = (
        _paragraph(escape(greeting))
        + _paragraph(escape(intro))
        + '<div style="margin:0 0 12px;padding:12px 16px;background:#f1f5f9;border-radius:8px">'
        f"<em>{escape(info_title)}:</em>{info_html}</div>"
        f'<p style="margin:20px 0"><a href="{href}" style="display:inline-block;'
        "padding:10px 18px;background:#0f766e;color:#ffffff;text-decoration:none;"
        f'border-radius:8px;font-weight:600">{escape(button)}</a></p>'
        '<p style="margin:0 0 12px;color:#64748b;font-size:13px">Nút không bấm được thì mở link '
        f'này:<br><a href="{href}" style="color:#1e3a8a;word-break:break-all">{href}</a></p>'
        + _paragraph(f"<em>{escape(note)}</em>")
    )
    return Mail(
        to=to,
        subject=subject,
        text=(
            f"{greeting}\n\n{intro}\n\n{info_title}:\n{info_text}\n\n{button}:\n{link}\n\n{note}\n\n"
            f"{SITE_NAME}\n{AUTO_NOTE}\n"
        ),
        html=_html(title, body),
    )


def verify_email(
    to: str, display_name: str, token: str, base_url: str, ttl_hours: int, created_at: datetime
) -> Mail:
    return _link_mail(
        to=to,
        subject=f"Xác minh email tài khoản {SITE_NAME}",
        title="Xác minh email",
        greeting=f"Chào {display_name},",
        intro=(
            f"Bạn vừa đăng ký tài khoản trên {SITE_NAME}. Xác minh email để kích hoạt tài khoản; "
            "chưa xác minh thì chưa đăng nhập được."
        ),
        info_title="Thông tin tài khoản",
        info=[
            ("Tên hiển thị", display_name),
            ("Email đăng ký", to),
            ("Ngày tạo", _vn_time(created_at)),
        ],
        button="Xác minh email",
        link=_link(base_url, "/verify-email", token),
        note=(
            f"Link dùng được một lần, hết hạn sau {ttl_hours} giờ. Nếu bạn không đăng ký thì bỏ qua "
            "mail này, tài khoản sẽ không được kích hoạt."
        ),
    )


def reset_password(to: str, display_name: str, token: str, base_url: str, ttl_minutes: int) -> Mail:
    return _link_mail(
        to=to,
        subject=f"Đặt lại mật khẩu {SITE_NAME}",
        title="Đặt lại mật khẩu",
        greeting=f"Chào {display_name},",
        intro="Có yêu cầu đặt lại mật khẩu cho tài khoản dùng email này.",
        info_title="Thông tin yêu cầu",
        info=[("Email tài khoản", to), ("Yêu cầu lúc", _vn_time(datetime.now(UTC)))],
        button="Đặt mật khẩu mới",
        link=_link(base_url, "/reset-password", token),
        note=(
            f"Link dùng được một lần, hết hạn sau {ttl_minutes} phút. Đặt mật khẩu mới xong, mọi phiên "
            "đăng nhập cũ bị đăng xuất. Nếu bạn không yêu cầu thì bỏ qua mail này, mật khẩu không đổi."
        ),
    )


def feedback_received(to: str, display_name: str, kind: str, content: str) -> Mail:
    label = FEEDBACK_KINDS.get(kind, kind)
    excerpt = content.strip()
    if len(excerpt) > FEEDBACK_EXCERPT_CHARS:
        excerpt = excerpt[:FEEDBACK_EXCERPT_CHARS].rstrip() + "…"
    greeting = f"Chào {display_name},"
    intro = (
        f"{SITE_NAME} đã nhận góp ý của bạn. Quản trị viên đọc từng góp ý; cảm ơn bạn đã giúp hệ thống "
        "tốt hơn."
    )
    quoted = (
        '<blockquote style="margin:0 0 12px;padding:10px 14px;background:#f1f5f9;border-radius:8px;'
        f'white-space:pre-wrap">{escape(excerpt)}</blockquote>'
    )
    return Mail(
        to=to,
        subject=f"Đã nhận góp ý của bạn ({label})",
        text=(
            f"{greeting}\n\n{intro}\n\nLoại: {label}\nNội dung:\n{excerpt}\n\n{SITE_NAME}\n{AUTO_NOTE}\n"
        ),
        html=_html(
            "Đã nhận góp ý",
            _paragraph(escape(greeting))
            + _paragraph(escape(intro))
            + _paragraph(f"Loại: <strong>{escape(label)}</strong>")
            + quoted,
        ),
    )
