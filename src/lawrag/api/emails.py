"""Nội dung các email gửi cho người dùng (bản chữ trơn và bản HTML).

Mọi chữ do người dùng nhập (tên hiển thị, nội dung góp ý) đều qua `html.escape` trước khi đặt vào bản
HTML. Mail không nhắc tới mật khẩu và không chứa gì ngoài link một lần cần cho việc đang làm.
"""

from __future__ import annotations

from html import escape
from urllib.parse import quote

from lawrag.api.mailer import Mail

SITE_NAME = "Hỏi đáp pháp luật lao động"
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


def _html(title: str, paragraphs: list[str], button: tuple[str, str] | None = None) -> str:
    """Khung HTML đơn giản, style viết inline vì nhiều trình đọc mail bỏ thẻ <style>."""
    body = "".join(f'<p style="margin:0 0 12px">{p}</p>' for p in paragraphs)
    if button:
        label, href = button
        body += (
            f'<p style="margin:20px 0"><a href="{escape(href)}" style="display:inline-block;'
            "padding:10px 18px;background:#0f766e;color:#ffffff;text-decoration:none;"
            f'border-radius:8px;font-weight:600">{escape(label)}</a></p>'
            '<p style="margin:0 0 12px;color:#64748b;font-size:13px">Nút không bấm được thì mở '
            f'link này: <br><a href="{escape(href)}" style="color:#1e3a8a">{escape(href)}</a></p>'
        )
    return (
        '<div style="font-family:Segoe UI,Roboto,Arial,sans-serif;font-size:15px;line-height:1.55;'
        'color:#0f172a;max-width:560px;margin:0 auto;padding:24px">'
        f'<h1 style="font-size:18px;margin:0 0 16px;color:#1e3a8a">{escape(title)}</h1>{body}'
        f'<p style="margin:24px 0 0;color:#64748b;font-size:13px">{SITE_NAME}</p></div>'
    )


def verify_email(to: str, display_name: str, token: str, base_url: str, ttl_hours: int) -> Mail:
    link = _link(base_url, "/verify-email", token)
    greeting = f"Chào {display_name},"
    intro = f"Bạn vừa đăng ký tài khoản trên {SITE_NAME}. Bấm link dưới đây để xác minh email:"
    note = (
        f"Link dùng được một lần, hết hạn sau {ttl_hours} giờ. Nếu bạn không đăng ký thì bỏ qua mail "
        "này, tài khoản sẽ không được kích hoạt."
    )
    return Mail(
        to=to,
        subject=f"Xác minh email tài khoản {SITE_NAME}",
        text=f"{greeting}\n\n{intro}\n{link}\n\n{note}\n\n{SITE_NAME}\n",
        html=_html(
            "Xác minh email",
            [escape(greeting), escape(intro), escape(note)],
            ("Xác minh email", link),
        ),
    )


def reset_password(to: str, display_name: str, token: str, base_url: str, ttl_minutes: int) -> Mail:
    link = _link(base_url, "/reset-password", token)
    greeting = f"Chào {display_name},"
    intro = "Có yêu cầu đặt lại mật khẩu cho tài khoản dùng email này. Bấm link dưới đây để đặt mật khẩu mới:"
    note = (
        f"Link dùng được một lần, hết hạn sau {ttl_minutes} phút. Đặt mật khẩu mới xong, mọi phiên "
        "đăng nhập cũ bị đăng xuất. Nếu bạn không yêu cầu thì bỏ qua mail này, mật khẩu không đổi."
    )
    return Mail(
        to=to,
        subject=f"Đặt lại mật khẩu {SITE_NAME}",
        text=f"{greeting}\n\n{intro}\n{link}\n\n{note}\n\n{SITE_NAME}\n",
        html=_html(
            "Đặt lại mật khẩu",
            [escape(greeting), escape(intro), escape(note)],
            ("Đặt mật khẩu mới", link),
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
        text=f"{greeting}\n\n{intro}\n\nLoại: {label}\nNội dung:\n{excerpt}\n\n{SITE_NAME}\n",
        html=_html(
            "Đã nhận góp ý",
            [escape(greeting), escape(intro), f"Loại: <strong>{escape(label)}</strong>", quoted],
        ),
    )
