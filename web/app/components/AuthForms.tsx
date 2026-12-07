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

import { CheckInbox, ResendVerification } from "./AuthEmailForms";
import { useAuth } from "./AuthProvider";
import { SubmitButton } from "./SubmitButton";

const MIN_PASSWORD = 8;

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
const userKey = (user: User | null) => (user ? `u${user.id}` : "guest");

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
  const [error, setError] = useState<string | null>(null);
  // Đúng mật khẩu nhưng email chưa xác minh (403 `email_unverified`): hiện nút gửi lại mail
  const [unverified, setUnverified] = useState(false);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    setUnverified(false);
    try {
      const signedIn = await login(email, password);
      setDone(true);
      setUser(signedIn);
      router.push(signedIn.role === "admin" ? "/admin" : safeNext(next));
    } catch (err) {
      setError(errorMessage(err));
      setUnverified(err instanceof ApiFailure && err.error.code === "email_unverified");
      setBusy(false);
    }
  }

  if (done) return <Redirecting />;
  if (user) return <SignedInNotice user={user} />;

  return (
    <form className="form-card" onSubmit={onSubmit}>
      <h1>Đăng nhập</h1>
      <label htmlFor="login-email">Email</label>
      <input
        id="login-email"
        type="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        autoComplete="email"
        required
      />
      <label htmlFor="login-password">Mật khẩu</label>
      <input
        id="login-password"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        required
      />
      <p className="small forgot-link">
        <Link href="/forgot-password">Quên mật khẩu?</Link>
      </p>
      {error && <p className="error">{error}</p>}
      {unverified && <ResendVerification email={email} />}
      <SubmitButton busy={busy} ready={Boolean(email && password)} busyLabel="Đang đăng nhập…">
        Đăng nhập
      </SubmitButton>
      <p className="muted">
        Chưa có tài khoản? <Link href="/register">Đăng ký</Link>. Không đăng nhập vẫn hỏi được, nhưng
        không có lịch sử hội thoại; câu hỏi vẫn được lưu để thống kê.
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
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!agreed) return setError("Bạn cần đọc và đồng ý với cách hệ thống xử lý dữ liệu.");
    if (password.length < MIN_PASSWORD) return setError("Mật khẩu phải có ít nhất 8 ký tự.");
    if (password !== confirm) return setError("Hai lần nhập mật khẩu không khớp.");
    setBusy(true);
    setError(null);
    try {
      const created = await register(email, password, name);
      if (!created.email_verified) {
        setPendingEmail(created.email);
        return;
      }
      setDone(true);
      setUser(created);
      router.push("/chat");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  if (pendingEmail) return <CheckInbox email={pendingEmail} />;
  if (done) return <Redirecting />;
  if (user) return <SignedInNotice user={user} />;

  return (
    <form className="form-card" onSubmit={onSubmit}>
      <h1>Đăng ký</h1>
      <label htmlFor="reg-name">Tên hiển thị (không bắt buộc, không trùng người khác)</label>
      <input
        id="reg-name"
        value={name}
        onChange={(e) => setName(e.target.value)}
        maxLength={120}
        autoComplete="name"
      />
      <label htmlFor="reg-email">Email</label>
      <input
        id="reg-email"
        type="email"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        autoComplete="email"
        required
      />
      <label htmlFor="reg-password">Mật khẩu (ít nhất 8 ký tự)</label>
      <input
        id="reg-password"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="new-password"
        required
      />
      <label htmlFor="reg-confirm">Nhập lại mật khẩu</label>
      <input
        id="reg-confirm"
        type="password"
        value={confirm}
        onChange={(e) => setConfirm(e.target.value)}
        autoComplete="new-password"
        required
      />
      <p className="muted small consent-notice">
        {REGISTER_NOTICE} <Link href="/about#data">Xem chi tiết</Link>.
      </p>
      <label className="checkbox consent">
        <input
          type="checkbox"
          checked={agreed}
          onChange={(e) => setAgreed(e.target.checked)}
        />
        {CONSENT_LABEL}
      </label>
      {error && <p className="error">{error}</p>}
      <SubmitButton
        busy={busy}
        ready={Boolean(agreed && email && password && confirm)}
        busyLabel="Đang tạo tài khoản…"
        hint={agreed ? undefined : "Đánh dấu đồng ý ở trên để đăng ký."}
        hintId="register-hint"
      >
        Đăng ký
      </SubmitButton>
      <p className="muted">
        Đã có tài khoản? <Link href="/login">Đăng nhập</Link>
      </p>
    </form>
  );
}

type Notice = { ok: boolean; text: string } | null;

// Thông tin cơ bản: họ tên sửa được, email và vai trò chỉ xem
export function ProfileInfoForm({ user }: { user: User }) {
  const { setUser } = useAuth();
  const [name, setName] = useState<string | null>(null);
  const [msg, setMsg] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);
  const shownName = name ?? user.display_name;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setMsg(null);
    try {
      setUser(await updateProfile(shownName));
      setName(null);
      setMsg({ ok: true, text: "Đã cập nhật thông tin." });
    } catch (err) {
      setMsg({ ok: false, text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      <label htmlFor="profile-name">Họ tên</label>
      <input
        id="profile-name"
        value={shownName}
        onChange={(e) => setName(e.target.value)}
        maxLength={120}
        autoComplete="name"
      />
      <label htmlFor="profile-email">Email</label>
      <input id="profile-email" value={user.email} readOnly disabled />
      <p className="muted small">
        {user.email_verified ? "Email đã xác minh. " : "Email chưa xác minh. "}
        Đổi email chưa được hỗ trợ.
      </p>
      <dl className="facts">
        <dt>Vai trò</dt>
        <dd>{roleLabel(user.role)}</dd>
        <dt>Tạo lúc</dt>
        <dd>{formatDateTime(user.created_at)}</dd>
      </dl>
      {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
      <SubmitButton
        busy={busy}
        ready={Boolean(shownName.trim()) && shownName !== user.display_name}
        busyLabel="Đang lưu…"
      >
        Cập nhật
      </SubmitButton>
    </form>
  );
}

// Đổi mật khẩu: backend đăng xuất các thiết bị khác, giữ phiên hiện tại
export function PasswordForm() {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [msg, setMsg] = useState<Notice>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (next.length < MIN_PASSWORD) {
      return setMsg({ ok: false, text: "Mật khẩu mới phải có ít nhất 8 ký tự." });
    }
    if (next !== confirm) return setMsg({ ok: false, text: "Hai lần nhập mật khẩu mới không khớp." });
    setBusy(true);
    setMsg(null);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setConfirm("");
      setMsg({ ok: true, text: "Đã đổi mật khẩu. Các thiết bị khác đã bị đăng xuất." });
    } catch (err) {
      setMsg({ ok: false, text: errorMessage(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      <label htmlFor="pw-current">Mật khẩu hiện tại</label>
      <input
        id="pw-current"
        type="password"
        value={current}
        onChange={(e) => setCurrent(e.target.value)}
        autoComplete="current-password"
        required
      />
      <label htmlFor="pw-next">Mật khẩu mới (ít nhất 8 ký tự)</label>
      <input
        id="pw-next"
        type="password"
        value={next}
        onChange={(e) => setNext(e.target.value)}
        autoComplete="new-password"
        required
      />
      <label htmlFor="pw-confirm">Xác nhận mật khẩu mới</label>
      <input
        id="pw-confirm"
        type="password"
        value={confirm}
        onChange={(e) => setConfirm(e.target.value)}
        autoComplete="new-password"
        required
      />
      {msg && <p className={msg.ok ? "success" : "error"}>{msg.text}</p>}
      <SubmitButton busy={busy} ready={Boolean(current && next && confirm)} busyLabel="Đang lưu…">
        Lưu thay đổi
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
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      await deleteAccount(password);
      setUser(null);
      router.push("/");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      <p>
        Xóa tài khoản sẽ xóa email, tên hiển thị, mọi hội thoại và phiên đăng nhập của bạn. Việc này
        không hoàn tác được. Đánh giá và góp ý bạn đã gửi vẫn còn nhưng không gắn với bạn và không còn
        email; bản ghi thống kê của các câu hỏi đã hỏi bị xóa chữ sau tối đa {RETENTION_DAYS} ngày.
      </p>
      <label htmlFor="del-password">Nhập lại mật khẩu để xác nhận</label>
      <input
        id="del-password"
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        autoComplete="current-password"
        required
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

export function Profile() {
  const { user, loading } = useAuth();
  if (loading) return <p className="muted">Đang tải…</p>;
  if (!user) {
    return (
      <p>
        Bạn chưa đăng nhập. <Link href="/login">Đăng nhập</Link> để xem hồ sơ.
      </p>
    );
  }
  return (
    <div className="profile">
      <section className="form-card">
        <h1>Thông tin cơ bản</h1>
        <ProfileInfoForm key={userKey(user)} user={user} />
      </section>
      <section className="form-card">
        <h2>Đổi mật khẩu</h2>
        <PasswordForm key={userKey(user)} />
      </section>
      <section className="form-card">
        <h2>Xóa tài khoản</h2>
        <DeleteAccountForm key={userKey(user)} user={user} />
      </section>
    </div>
  );
}
