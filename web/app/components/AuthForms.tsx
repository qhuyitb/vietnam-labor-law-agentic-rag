"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import {
  ApiFailure,
  changePassword,
  deleteAccount,
  errorMessage,
  login,
  logout,
  register,
  updateProfile,
} from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { safeNext } from "@/lib/nav.ts";
import { roleLabel } from "@/lib/labels.ts";
import { CONSENT_LABEL, REGISTER_NOTICE, RETENTION_DAYS } from "@/lib/privacy.ts";
import type { User } from "@/lib/types.ts";
import {
  EMAIL_FORMAT_ERROR,
  confirmError,
  isEmail,
  newPasswordError,
  passwordPairOk,
} from "@/lib/validation.ts";

import { CheckInbox, ResendVerification } from "./AuthEmailForms";
import { useAuth } from "./AuthProvider";
import { ArrowLeftIcon, LockIcon } from "./chat/icons";
import { FieldError, FieldOk, PasswordInput } from "./Field";
import { SubmitButton } from "./SubmitButton";

// Mã lỗi của backend (ErrorOut.code), dùng để đặt lỗi dưới đúng ô
const codeOf = (err: unknown) => (err instanceof ApiFailure ? err.error.code : null);
const statusOf = (err: unknown) => (err instanceof ApiFailure ? err.error.status : null);

// "← Quay lại Hỏi đáp": người muốn hỏi ngay mà không cần tài khoản về được trang chat bằng một lần bấm
export function BackToChat() {
  return (
    <Link href="/chat" className="back-link">
      <ArrowLeftIcon /> Quay lại Hỏi đáp
    </Link>
  );
}

// Đang đăng nhập mà mở trang đăng nhập/đăng ký: nói rõ là ai, muốn dùng tài khoản khác thì đăng
// xuất trước. Không để form trống, vì đăng nhập tài khoản khác sẽ thay phiên hiện tại mà người dùng
// không biết.
function SignedInNotice({ user }: { user: User }) {
  const { setUser } = useAuth();
  const [busy, setBusy] = useState(false);

  async function switchAccount() {
    setBusy(true);
    try {
      await logout();
    } catch {
      // backend lỗi: vẫn coi như đã đăng xuất ở giao diện
    }
    setUser(null);
  }

  return (
    <div className="form-card">
      <h1>Bạn đang đăng nhập</h1>
      <p>
        Tài khoản <strong>{user.email}</strong> ({roleLabel(user.role)}).
      </p>
      <div className="row-actions">
        <Link href="/chat" className="button">
          Về trang hỏi đáp
        </Link>
        <button type="button" className="secondary" onClick={() => void switchAccount()} disabled={busy}>
          Đăng xuất để dùng tài khoản khác
        </button>
      </div>
    </div>
  );
}

const Redirecting = () => <p className="muted">Thành công, đang chuyển trang…</p>;

// Next 16 bật `cacheComponents` giữ trang đã rời ở trạng thái ẩn để quay lại nhanh, nên state của
// form còn nguyên khi quay lại: đăng nhập xong (form đang "đang chuyển trang"), đăng xuất, mở lại
// /login thì kẹt ở form cũ. Gắn `key` theo người dùng: đăng nhập hay đăng xuất là dựng form mới.
export const userKey = (user: User | null) => (user ? `u${user.id}` : "guest");

export function LoginForm() {
  const { user } = useAuth();
  return <LoginFormInner key={userKey(user)} />;
}

export function RegisterForm() {
  const { user } = useAuth();
  return <RegisterFormInner key={userKey(user)} />;
}

function LoginFormInner() {
  const { user, setUser } = useAuth();
  const router = useRouter();
  // `/login?next=/chat` (nút đăng nhập trong cửa sổ chat nhỏ, #160): chỉ nhận đường dẫn trong trang
  // công khai, tránh bị dùng chuyển người dùng sang trang khác
  const next = useSearchParams().get("next");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [emailError, setEmailError] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  // Lỗi không thuộc ô nào (tài khoản bị khóa, mất mạng, thao tác quá nhanh)
  const [error, setError] = useState<string | null>(null);
  // Đúng mật khẩu nhưng email chưa xác minh (403 `email_unverified`): hiện nút gửi lại mail
  const [unverified, setUnverified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!isEmail(email)) return setEmailError(EMAIL_FORMAT_ERROR);
    setBusy(true);
    setError(null);
    setPasswordError(null);
    setUnverified(false);
    try {
      const signedIn = await login(email, password);
      setDone(true);
      setUser(signedIn);
      router.push(signedIn.role === "admin" ? "/admin" : safeNext(next));
    } catch (err) {
      // 401 là sai email hoặc mật khẩu (backend không nói cái nào sai): báo ở ô mật khẩu
      if (statusOf(err) === 401) setPasswordError("Sai email hoặc mật khẩu.");
      else setError(errorMessage(err));
      setUnverified(codeOf(err) === "email_unverified");
      setBusy(false);
    }
  }

  if (done) return <Redirecting />;
  if (user) return <SignedInNotice user={user} />;

  return (
    <form className="form-card" onSubmit={onSubmit} noValidate>
      <BackToChat />
      <h1>Chào mừng trở lại</h1>
      <p className="auth-sub">Đăng nhập để xem lại lịch sử hỏi đáp.</p>
      <label htmlFor="login-email">Email</label>
      <input
        id="login-email"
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
        aria-describedby={emailError ? "login-email-error" : undefined}
      />
      <FieldError id="login-email-error" text={emailError} />
      <label htmlFor="login-password">Mật khẩu</label>
      <PasswordInput
        id="login-password"
        value={password}
        onChange={(v) => {
          setPassword(v);
          setPasswordError(null);
        }}
        autoComplete="current-password"
        error={passwordError}
      />
      <p className="small forgot-link">
        <Link href="/forgot-password">Quên mật khẩu?</Link>
      </p>
      {error && <p className="error">{error}</p>}
      {unverified && <ResendVerification email={email} />}
      <SubmitButton busy={busy} ready={Boolean(email && password)} busyLabel="Đang đăng nhập…">
        Đăng nhập
      </SubmitButton>
      <p className="muted auth-switch">
        Chưa có tài khoản? <Link href="/register">Đăng ký</Link>
      </p>
    </form>
  );
}

function RegisterFormInner() {
  const { user, setUser } = useAuth();
  const [done, setDone] = useState(false);
  // Đăng ký xong nhưng phải xác minh email: chưa có phiên, hiện màn "kiểm tra hộp thư"
  const [pendingEmail, setPendingEmail] = useState<string | null>(null);
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [agreed, setAgreed] = useState(false);
  // Lỗi định dạng chỉ báo sau khi rời ô (đang gõ dở thì chưa báo)
  const [emailTouched, setEmailTouched] = useState(false);
  const [passwordTouched, setPasswordTouched] = useState(false);
  // Lỗi backend trả về cho từng ô (trùng tên, trùng email)
  const [nameError, setNameError] = useState<string | null>(null);
  const [emailTaken, setEmailTaken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const emailError = emailTaken ?? (emailTouched && email && !isEmail(email) ? EMAIL_FORMAT_ERROR : null);
  const passwordError = passwordTouched || confirm ? newPasswordError(password) : null;
  const mismatch = confirmError(password, confirm);
  const formOk = isEmail(email) && passwordPairOk(password, confirm);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !agreed || !formOk) {
      setEmailTouched(true);
      setPasswordTouched(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const created = await register(email, password, name);
      if (!created.email_verified) {
        setPendingEmail(created.email);
        setBusy(false);
        return;
      }
      setDone(true);
      setUser(created);
      router.push("/chat");
    } catch (err) {
      const code = codeOf(err);
      if (code === "name_taken") setNameError(errorMessage(err));
      else if (code === "email_taken") setEmailTaken(errorMessage(err));
      else setError(errorMessage(err));
      setBusy(false);
    }
  }

  // Nhập sai email: quay lại form, giữ tên và mật khẩu, xóa email để gõ lại
  function restart() {
    setPendingEmail(null);
    setEmail("");
    setEmailTouched(false);
  }

  if (pendingEmail) return <CheckInbox email={pendingEmail} onRestart={restart} />;
  if (done) return <Redirecting />;
  if (user) return <SignedInNotice user={user} />;

  return (
    <form className="form-card" onSubmit={onSubmit} noValidate>
      <BackToChat />
      <h1>Tạo tài khoản mới</h1>
      <p className="auth-sub">Lưu lịch sử hỏi đáp trên mọi thiết bị.</p>
      <label htmlFor="reg-name">Tên hiển thị (không bắt buộc)</label>
      <input
        id="reg-name"
        value={name}
        onChange={(e) => {
          setName(e.target.value);
          setNameError(null);
        }}
        maxLength={120}
        autoComplete="nickname"
        placeholder="Để trống thì lấy theo email"
        aria-invalid={nameError ? true : undefined}
        aria-describedby={nameError ? "reg-name-error" : undefined}
      />
      <FieldError id="reg-name-error" text={nameError} />
      <label htmlFor="reg-email">Email</label>
      <input
        id="reg-email"
        type="email"
        value={email}
        onChange={(e) => {
          setEmail(e.target.value);
          setEmailTaken(null);
        }}
        onBlur={() => setEmailTouched(true)}
        autoComplete="email"
        placeholder="email@example.com"
        required
        aria-invalid={emailError ? true : undefined}
        aria-describedby={emailError ? "reg-email-error" : undefined}
      />
      <FieldError id="reg-email-error" text={emailError} />
      <label htmlFor="reg-password">Mật khẩu</label>
      <PasswordInput
        id="reg-password"
        placeholder="Ít nhất 8 ký tự"
        value={password}
        onChange={setPassword}
        onBlur={() => setPasswordTouched(true)}
        autoComplete="new-password"
        error={passwordError}
      />
      <label htmlFor="reg-confirm">Nhập lại mật khẩu</label>
      <PasswordInput
        id="reg-confirm"
        value={confirm}
        onChange={setConfirm}
        autoComplete="new-password"
        error={mismatch}
      />
      {confirm && !mismatch && !passwordError && <FieldOk text="Mật khẩu đã khớp." />}
      {/* Một dòng đồng ý; câu tóm tắt lưu gì (review #129, #133) gập trong "Lưu những gì?" để form
          bớt chữ, bản đầy đủ ở trang Giới thiệu */}
      <label className="checkbox consent">
        <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        {CONSENT_LABEL}
      </label>
      <details className="consent-details small">
        <summary>Lưu những gì?</summary>
        <p className="muted">
          {REGISTER_NOTICE} <Link href="/about#data">Xem chi tiết</Link>
        </p>
      </details>
      {error && <p className="error">{error}</p>}
      <SubmitButton
        busy={busy}
        ready={agreed && formOk}
        busyLabel="Đang tạo tài khoản…"
        hint={agreed ? undefined : "Tích ô đồng ý để đăng ký."}
        hintId="register-hint"
      >
        Đăng ký
      </SubmitButton>
      <p className="muted auth-switch">
        Đã có tài khoản? <Link href="/login">Đăng nhập</Link>
      </p>
    </form>
  );
}

// Báo lên trang tài khoản để hiện banner thành công ở đầu trang
type OnSaved = (text: string) => void;

// Thông tin cơ bản: tên hiển thị sửa được; email, vai trò, ngày tạo chỉ xem
export function ProfileInfoForm({ user, onSaved }: { user: User; onSaved: OnSaved }) {
  const { setUser } = useAuth();
  const [name, setName] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const shownName = name ?? user.display_name;
  const changed = shownName.trim() !== user.display_name;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !changed) return;
    setBusy(true);
    setError(null);
    try {
      setUser(await updateProfile(shownName));
      setName(null);
      onSaved("Đã lưu tên hiển thị.");
    } catch (err) {
      if (codeOf(err) === "name_taken") setNameError(errorMessage(err));
      else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <label htmlFor="profile-name">Tên hiển thị</label>
      <input
        id="profile-name"
        value={shownName}
        onChange={(e) => {
          setName(e.target.value);
          setNameError(null);
        }}
        maxLength={120}
        autoComplete="nickname"
        aria-invalid={nameError ? true : undefined}
        aria-describedby={nameError ? "profile-name-error" : "profile-name-help"}
      />
      {nameError ? (
        <FieldError id="profile-name-error" text={nameError} />
      ) : (
        <p id="profile-name-help" className="muted small field-help">
          Không trùng người khác. Để trống thì lấy phần trước @ của email.
        </p>
      )}
      <label htmlFor="profile-email">Email</label>
      <div className="readonly-field">
        <LockIcon />
        <input
          id="profile-email"
          value={user.email}
          readOnly
          aria-describedby="profile-email-help"
        />
      </div>
      <p id="profile-email-help" className="muted small field-help">
        {user.email_verified ? "Email đã xác minh." : "Email chưa xác minh."} Hiện chưa hỗ trợ đổi
        email.
      </p>
      <dl className="facts">
        <dt>Vai trò</dt>
        <dd>{roleLabel(user.role)}</dd>
        <dt>Ngày tạo tài khoản</dt>
        <dd>{formatDateTime(user.created_at)}</dd>
      </dl>
      {error && <p className="error">{error}</p>}
      <SubmitButton busy={busy} ready={changed} busyLabel="Đang lưu…">
        Lưu thay đổi
      </SubmitButton>
    </form>
  );
}

// Đổi mật khẩu: backend đăng xuất các thiết bị khác, giữ phiên hiện tại
export function PasswordForm({ onSaved }: { onSaved: OnSaved }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [nextTouched, setNextTouched] = useState(false);
  const [currentError, setCurrentError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Trùng mật khẩu cũ thì báo ngay; thiếu ký tự thì báo sau khi rời ô hoặc khi đã gõ ô nhập lại
  const nextError =
    next && current && next === current
      ? newPasswordError(next, current)
      : nextTouched || confirm
        ? newPasswordError(next, current)
        : null;
  const mismatch = confirmError(next, confirm);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !current || !passwordPairOk(next, confirm, current)) {
      setNextTouched(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setNextTouched(false);
      onSaved("Đã đổi mật khẩu. Các thiết bị khác đã bị đăng xuất.");
    } catch (err) {
      // 400 "mật khẩu hiện tại không đúng" thuộc ô mật khẩu hiện tại
      if (statusOf(err) === 400 && /hiện tại không đúng/.test(errorMessage(err))) {
        setCurrentError(errorMessage(err));
      } else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <label htmlFor="pw-current">Mật khẩu hiện tại</label>
      <PasswordInput
        id="pw-current"
        value={current}
        onChange={(v) => {
          setCurrent(v);
          setCurrentError(null);
        }}
        autoComplete="current-password"
        error={currentError}
      />
      <label htmlFor="pw-next">Mật khẩu mới (ít nhất 8 ký tự)</label>
      <PasswordInput
        id="pw-next"
        value={next}
        onChange={setNext}
        onBlur={() => setNextTouched(true)}
        autoComplete="new-password"
        error={nextError}
      />
      <label htmlFor="pw-confirm">Xác nhận mật khẩu mới</label>
      <PasswordInput
        id="pw-confirm"
        value={confirm}
        onChange={setConfirm}
        autoComplete="new-password"
        error={mismatch}
      />
      {confirm && !mismatch && !nextError && <FieldOk text="Mật khẩu đã khớp." />}
      {error && <p className="error">{error}</p>}
      <SubmitButton
        busy={busy}
        ready={Boolean(current) && passwordPairOk(next, confirm, current)}
        busyLabel="Đang lưu…"
      >
        Đổi mật khẩu
      </SubmitButton>
    </form>
  );
}

// Xóa tài khoản: nhập lại mật khẩu và tích xác nhận. Backend xóa hội thoại, phiên đăng nhập và tài
// khoản; số liệu thống kê còn lại không gắn với bạn. Quản trị viên không tự xóa qua API nên chỉ
// hiện hướng dẫn, không hiện form (tránh nhấn rồi mới nhận lỗi).
export function DeleteAccountForm({ user }: { user: User }) {
  const { setUser } = useAuth();
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [understood, setUnderstood] = useState(false);
  const [passwordError, setPasswordError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (user.role === "admin") {
    return (
      <div className="stack">
        <p>
          Tài khoản quản trị không tự xóa được trên giao diện, để tránh xóa nhầm quản trị viên cuối
          cùng. Nhờ người giữ máy chủ thu hồi quyền admin trước bằng{" "}
          <code>python -m lawrag.api.manage revoke-admin</code>, sau đó tài khoản xóa được như bình
          thường.
        </p>
      </div>
    );
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !password || !understood) return;
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(password);
      setUser(null);
      router.push("/");
    } catch (err) {
      if (statusOf(err) === 400) setPasswordError(errorMessage(err));
      else setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <p>
        Xóa tài khoản sẽ xóa email, tên hiển thị, mọi hội thoại và phiên đăng nhập của bạn. Việc này
        không hoàn tác được. Đánh giá và góp ý bạn đã gửi vẫn còn nhưng không gắn với bạn và không còn
        email; bản ghi thống kê của các câu hỏi đã hỏi bị xóa chữ sau tối đa {RETENTION_DAYS} ngày.
      </p>
      <label htmlFor="del-password">Nhập lại mật khẩu để xác nhận</label>
      <PasswordInput
        id="del-password"
        value={password}
        onChange={(v) => {
          setPassword(v);
          setPasswordError(null);
        }}
        autoComplete="current-password"
        error={passwordError}
      />
      <label className="checkbox">
        <input
          type="checkbox"
          checked={understood}
          onChange={(e) => setUnderstood(e.target.checked)}
        />
        Tôi hiểu tài khoản và hội thoại sẽ bị xóa vĩnh viễn
      </label>
      {error && <p className="error">{error}</p>}
      <SubmitButton
        busy={busy}
        ready={Boolean(password && understood)}
        busyLabel="Đang xóa…"
        className="danger"
      >
        Xóa tài khoản
      </SubmitButton>
    </form>
  );
}
