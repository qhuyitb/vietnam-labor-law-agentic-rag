"""Gửi email: xác minh tài khoản, đặt lại mật khẩu, xác nhận đã nhận góp ý.

Hai backend chọn bằng `MAIL_BACKEND`:

- `log` (mặc định): không gửi gì, ghi người nhận, tiêu đề và nội dung (cả link) vào log. Chạy được
  khi không có máy chủ mail; dev copy link từ log. Test dùng `LogMailer` để đọc lại mail đã "gửi".
- `smtp`: gửi thật bằng `smtplib` của thư viện chuẩn (không thêm dependency). Dev trỏ vào Mailpit
  (bắt mọi mail, xem trên trình duyệt, không gửi ra ngoài), demo trỏ vào Gmail SMTP với app password.

Mail gửi sau khi đã trả response (FastAPI `BackgroundTasks`), nên máy chủ mail chậm hay lỗi không làm
request đăng ký, quên mật khẩu hay góp ý chậm hoặc hỏng; lỗi gửi chỉ ghi log. Đổi lại người dùng không
biết mail có tới không, nên trang nào hứa gửi mail cũng có nút gửi lại.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from typing import Protocol

from lawrag.config import Settings

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    html: str | None = None


class Mailer(Protocol):
    def send(self, mail: Mail) -> None:
        """Gửi một mail; lỗi thì ném exception (bên gọi qua `deliver` chỉ ghi log)."""


class LogMailer:
    """Ghi mail vào log thay vì gửi; giữ danh sách `sent` để test đọc lại."""

    def __init__(self) -> None:
        self.sent: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.sent.append(mail)
        log.info("mail (MAIL_BACKEND=log) tới %s: %s\n%s", mail.to, mail.subject, mail.text)


class SmtpMailer:
    """Gửi qua SMTP: không mã hóa (Mailpit), STARTTLS (Gmail cổng 587) hoặc SSL (cổng 465)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _message(self, mail: Mail) -> EmailMessage:
        s = self.settings
        msg = EmailMessage()
        name, address = parseaddr(s.mail_from)
        msg["From"] = formataddr((name, address)) if address else s.mail_from
        msg["To"] = mail.to
        msg["Subject"] = mail.subject
        msg["Message-ID"] = make_msgid(domain=address.rpartition("@")[2] or None)
        msg.set_content(mail.text)
        if mail.html:
            msg.add_alternative(mail.html, subtype="html")
        return msg

    def send(self, mail: Mail) -> None:
        s = self.settings
        msg = self._message(mail)
        if s.smtp_security == "ssl":
            context = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_s, context=context
            ) as smtp:
                self._login_and_send(smtp, msg)
            return
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_s) as smtp:
            if s.smtp_security == "starttls":
                smtp.starttls(context=ssl.create_default_context())
            self._login_and_send(smtp, msg)

    def _login_and_send(self, smtp: smtplib.SMTP, msg: EmailMessage) -> None:
        if self.settings.smtp_user:
            smtp.login(self.settings.smtp_user, self.settings.smtp_password)
        smtp.send_message(msg)


def make_mailer(settings: Settings) -> Mailer:
    return SmtpMailer(settings) if settings.mail_backend == "smtp" else LogMailer()


def deliver(mailer: Mailer, mail: Mail) -> None:
    """Gửi và nuốt lỗi (chạy sau khi đã trả response, không còn ai nhận exception): chỉ ghi log,
    không ghi nội dung mail vì có link một lần."""
    try:
        mailer.send(mail)
    except Exception:
        log.exception("gửi mail tới %s thất bại: %s", mail.to, mail.subject)
