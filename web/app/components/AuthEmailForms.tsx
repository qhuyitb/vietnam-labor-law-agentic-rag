"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";

import {
  ApiFailure,
  errorMessage,
  forgotPassword,
  resendVerification,
  resetPassword,
  verifyEmail,
} from "@/lib/api.ts";

import {
  EMAIL_FORMAT_ERROR,
  confirmError,
  isEmail,
  newPasswordError,
  passwordPairOk,
} from "@/lib/validation.ts";

import { useAuth } from "./AuthProvider";
import { ArrowLeftIcon } from "./chat/icons";
import { FieldError, FieldOk, PasswordInput } from "./Field";
import { SubmitButton } from "./SubmitButton";
// Khớp EMAIL_RESEND_COOLDOWN_S của backend: bấm sớm hơn thì backend cũng không gửi thêm mail
const RESEND_COOLDOWN_S = 60;

type Notice = { ok: boolean; text: string } | null;

// Nút gửi lại mail xác minh: backend luôn trả 204 (không lộ email nào có tài khoản), nên câu báo
// thành công nói "nếu" thay vì khẳng định. `justSent`: mail vừa được gửi lúc đăng ký, đếm ngược ngay
export function ResendVerification({
  email,
  justSent = false,
}: {
  email: string;
  justSent?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Notice>(null);
  const [wait, setWait] = useState(justSent ? RESEND_COOLDOWN_S : 0);

  useEffect(() => {
    if (wait <= 0) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  async function resend() {
    if (busy || wait > 0 || !email) return;
    setBusy(true);
    setMsg(null);
    try {
      await resendVerification(email);
      setWait(RESEND_COOLDOWN_S);
      setMsg({
        ok: true,
        text: "Nếu email này đang chờ xác minh, mail đã được gửi. Mở thư mới nhất, link trong thư cũ hết dùng được.",
      });
    } catch (err) {
      setMsg({ ok: false, text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack">
      <button
        type="button"
        className="secondary"
        onClick={() => void resend()}
        disabled={busy || wait > 0}
      >
        {busy ? "Đang gửi…" : wait > 0 ? `Gửi lại sau ${wait}s` : "Gửi lại mail xác minh"}
      </button>
      {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
    </div>
  );
}

// Màn sau khi đăng ký: chưa đăng nhập, chờ người dùng bấm link trong mail. `onRestart`: quay lại form
// đăng ký khi gõ sai email (đăng ký tạm với email sai tự hết hạn, backend xóa sau 24 giờ)
export function CheckInbox({ email, onRestart }: { email: string; onRestart?: () => void }) {
  return (
    <div className="form-card">
      <h1>Kiểm tra hộp thư</h1>
      <p>
        Mail xác minh đã được gửi tới <strong>{email}</strong>. Bấm link trong mail để kích hoạt tài
        khoản; link hết hạn sau 24 giờ.
      </p>
      <p className="muted small">
        Không thấy mail thì xem cả thư mục Spam hoặc Quảng cáo, hoặc gửi lại.
      </p>
      <ResendVerification email={email} justSent />
      {onRestart && (
        <p className="muted small">
          Nhập sai email?{" "}
          <button type="button" className="link-button" onClick={onRestart}>
            Đăng ký lại với email khác
          </button>
        </p>
      )}
      <p className="muted">
        Đã xác minh? <Link href="/login">Đăng nhập</Link>
      </p>
    </div>
  );
}

// /verify-email?token=...: gửi token một lần khi mở trang. Trong chế độ dev React chạy effect hai
// lần; token chỉ dùng được một lần nên giữ cờ trong ref để không gửi lần hai rồi báo lỗi nhầm
export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const { user, setUser } = useAuth();
  const sent = useRef(false);
  const [state, setState] = useState<"working" | "done" | "failed">(token ? "working" : "failed");
  const [error, setError] = useState<string>("Link xác minh thiếu mã. Mở lại đúng link trong mail.");

  useEffect(() => {
    if (!token || sent.current) return;
    sent.current = true;
    verifyEmail(token)
      // Backend đã đăng nhập sẵn (đặt cookie): dừng ở thẻ thành công, người dùng tự bấm vào hỏi đáp
      .then((verified) => {
        setUser(verified);
        setState("done");
      })
      .catch((err: unknown) => {
        setError(errorMessage(err));
        setState("failed");
      });
  }, [token, setUser]);

  if (state === "working") return <p className="muted">Đang xác minh email…</p>;
  if (state === "done") {
    return (
      <div className="form-card">
        <h1 className="auth-done">Kích hoạt tài khoản thành công</h1>
        <p>
          Email {user ? <strong>{user.email}</strong> : "của bạn"} đã được xác minh và bạn đã đăng
          nhập. Từ giờ lịch sử hội thoại được lưu vào tài khoản.
        </p>
        <Link href="/chat" className="button">
          Bắt đầu hỏi đáp
        </Link>
      </div>
    );
  }
  return (
    <div className="form-card">
      <h1>Không xác minh được</h1>
      <p className="error">{error}</p>
      <p>
        Link chỉ dùng được một lần và có hạn. <Link href="/login">Đăng nhập</Link> để nhận mail
        xác minh mới; đã quá 24 giờ thì <Link href="/register">đăng ký lại</Link>.
      </p>
    </div>
  );
}

export function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!isEmail(email)) return setEmailError(EMAIL_FORMAT_ERROR);
    setBusy(true);
    setError(null);
    try {
      await forgotPassword(email);
      setSentTo(email.trim());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (sentTo) {
    return (
      <div className="form-card">
        <h1>Kiểm tra hộp thư</h1>
        <p>
          Nếu <strong>{sentTo}</strong> có tài khoản, mail đặt lại mật khẩu đã được gửi. Link hết hạn
          sau 30 phút và chỉ dùng được một lần.
        </p>
        <p className="muted small">
          Không thấy mail thì xem cả thư mục Spam hoặc Quảng cáo. Mỗi phút chỉ gửi được một mail.
        </p>
        <p className="muted">
          <Link href="/login">Về trang đăng nhập</Link>
        </p>
      </div>
    );
  }

  return (
    <form className="form-card" onSubmit={onSubmit} noValidate>
      <Link href="/login" className="back-link">
        <ArrowLeftIcon /> Quay lại đăng nhập
      </Link>
      <h1>Quên mật khẩu</h1>
      <p className="auth-sub">Nhập email đã đăng ký, hệ thống gửi link để đặt mật khẩu mới.</p>
      <label htmlFor="forgot-email">Email</label>
      <input
        id="forgot-email"
        type="email"
        value={email}
        onChange={(e) => {
          setEmail(e.target.value);
          setEmailError(null);
        }}
        onBlur={() => setEmailError(email && !isEmail(email) ? EMAIL_FORMAT_ERROR : null)}
        autoComplete="email"
        placeholder="email@example.com"
        required
        aria-invalid={emailError ? true : undefined}
        aria-describedby={emailError ? "forgot-email-error" : undefined}
      />
      <FieldError id="forgot-email-error" text={emailError} />
      {error && <p className="error">{error}</p>}
      <SubmitButton busy={busy} ready={Boolean(email)} busyLabel="Đang gửi…">
        Gửi link đặt lại
      </SubmitButton>
    </form>
  );
}

export function ResetPasswordForm() {
  const token = useSearchParams().get("token") ?? "";
  const { setUser } = useAuth();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);

  const passwordError = touched || confirm ? newPasswordError(password) : null;
  const mismatch = confirmError(password, confirm);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !passwordPairOk(password, confirm)) return setTouched(true);
    setBusy(true);
    setError(null);
    try {
      await resetPassword(token, password);
      // Backend xóa cookie phiên: giao diện cũng về khách, không thì trang đăng nhập báo "đang đăng nhập"
      setUser(null);
      setDone(true);
    } catch (err) {
      setError(errorMessage(err));
      setExpired(err instanceof ApiFailure && err.error.code === "token_invalid");
    } finally {
      setBusy(false);
    }
  }

  if (!token) {
    return (
      <div className="form-card">
        <h1>Đặt lại mật khẩu</h1>
        <p className="error">Link thiếu mã. Mở lại đúng link trong mail.</p>
        <p>
          <Link href="/forgot-password">Gửi link mới</Link>
        </p>
      </div>
    );
  }

  if (done) {
    return (
      <div className="form-card">
        <h1>Đã đặt mật khẩu mới</h1>
        <p>Mọi phiên đăng nhập cũ đã bị đăng xuất. Đăng nhập lại bằng mật khẩu mới.</p>
        <Link href="/login" className="button">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <form className="form-card" onSubmit={onSubmit} noValidate>
      <Link href="/login" className="back-link">
        <ArrowLeftIcon /> Quay lại đăng nhập
      </Link>
      <h1>Đặt mật khẩu mới</h1>
      <p className="auth-sub">Đặt xong, mọi thiết bị đang đăng nhập sẽ bị đăng xuất.</p>
      <label htmlFor="reset-password">Mật khẩu mới</label>
      <PasswordInput
        id="reset-password"
        placeholder="Ít nhất 8 ký tự"
        value={password}
        onChange={setPassword}
        onBlur={() => setTouched(true)}
        autoComplete="new-password"
        error={passwordError}
      />
      <label htmlFor="reset-confirm">Nhập lại mật khẩu mới</label>
      <PasswordInput
        id="reset-confirm"
        value={confirm}
        onChange={setConfirm}
        autoComplete="new-password"
        error={mismatch}
      />
      {confirm && !mismatch && !passwordError && <FieldOk text="Mật khẩu đã khớp." />}
      {error && <p className="error">{error}</p>}
      {expired && (
        <p>
          <Link href="/forgot-password">Gửi link đặt lại mới</Link>
        </p>
      )}
      <SubmitButton busy={busy} ready={passwordPairOk(password, confirm)} busyLabel="Đang lưu…">
        Đặt mật khẩu mới
      </SubmitButton>
    </form>
  );
}
