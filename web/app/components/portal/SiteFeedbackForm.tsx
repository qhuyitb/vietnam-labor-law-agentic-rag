"use client";

import { useEffect, useState, type FormEvent } from "react";

import { errorMessage, sendSiteFeedback } from "@/lib/api.ts";
import { SITE_FEEDBACK_KIND_LABELS } from "@/lib/labels.ts";
import type { SiteFeedbackKind } from "@/lib/types.ts";

import { useAuth } from "../AuthProvider";
import { ConfirmDialog } from "../chat/ConfirmDialog";
import { SubmitButton } from "../SubmitButton";

const KINDS = Object.keys(SITE_FEEDBACK_KIND_LABELS) as SiteFeedbackKind[];
// Nội dung ngắn hơn thì nút gửi khóa lại (trước đây bấm được rồi mới báo lỗi "quá ngắn")
const MIN_CHARS = 5;
// Hộp xác nhận chuyển sang "đã gửi" rồi tự đóng sau chừng này (ms)
const DONE_CLOSE_MS = 2000;

// Góp ý chung về hệ thống. Tài khoản đã đăng nhập không cần điền email.
//
// Nút gửi dùng SubmitButton: sẵn sàng, đang gửi, khóa khi nội dung chưa đủ (có dòng nói còn thiếu gì).
// Bấm gửi thì hỏi xác nhận (hộp ConfirmDialog, xem lại loại và nội dung) rồi mới gửi thật. Gửi xong
// chính hộp đó báo "đã gửi" rồi tự đóng sau vài giây, không để lại dòng thông báo trong form. Gửi lỗi
// thì đóng hộp, lỗi hiện trong form tới khi người dùng sửa (đổi loại hoặc gõ lại).
export function SiteFeedbackForm() {
  const { user } = useAuth();
  const [kind, setKind] = useState<SiteFeedbackKind>("bug");
  const [content, setContent] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [sent, setSent] = useState(false);
  const length = content.trim().length;
  const ready = length >= MIN_CHARS;

  // đã gửi: hộp báo kết quả vài giây rồi tự đóng
  useEffect(() => {
    if (!sent) return;
    const t = window.setTimeout(closeDialog, DONE_CLOSE_MS);
    return () => window.clearTimeout(t);
  }, [sent]);

  function closeDialog() {
    setConfirming(false);
    setSent(false);
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!ready) {
      return setNotice({ ok: false, text: "Nội dung góp ý quá ngắn." });
    }
    setNotice(null);
    setConfirming(true);
  }

  async function send() {
    setBusy(true);
    try {
      await sendSiteFeedback(kind, content.trim(), user ? "" : email);
      setContent("");
      setSent(true);
    } catch (err) {
      setNotice({ ok: false, text: errorMessage(err) });
      setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit}>
      <fieldset className="kind-group">
        <legend>Loại góp ý</legend>
        {KINDS.map((k) => (
          <label key={k} className="kind-chip">
            <input
              type="radio"
              name="fb-kind"
              value={k}
              checked={kind === k}
              onChange={() => {
                setKind(k);
                setNotice(null);
              }}
            />
            <span>{SITE_FEEDBACK_KIND_LABELS[k]}</span>
          </label>
        ))}
      </fieldset>
      <label htmlFor="fb-content">Nội dung</label>
      <textarea
        id="fb-content"
        value={content}
        onChange={(e) => {
          setContent(e.target.value);
          setNotice(null);
        }}
        maxLength={2000}
        rows={6}
        placeholder={
          kind === "missing_document"
            ? "Văn bản nào còn thiếu? Ví dụ: Nghị định 12/2022/NĐ-CP về xử phạt vi phạm hành chính…"
            : "Bạn gặp vấn đề gì hoặc muốn hệ thống có thêm gì?"
        }
        required
      />
      {user ? (
        <p className="account-line small">
          Gửi với tài khoản <strong>{user.email}</strong>.
        </p>
      ) : (
        <>
          <label htmlFor="fb-email">Email để nhận phản hồi (không bắt buộc)</label>
          <input
            id="fb-email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="email"
          />
        </>
      )}
      {notice && (
        // key: thông báo mới thì dựng lại để chạy lại hiệu ứng hiện ra
        <p
          key={notice.text}
          className={`form-notice ${notice.ok ? "success" : "error"}`}
          role={notice.ok ? "status" : "alert"}
        >
          {notice.ok && (
            <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
              <path d="M5 12.5l4.5 4.5L19 7.5" pathLength={1} />
            </svg>
          )}
          <span>{notice.text}</span>
        </p>
      )}
      <SubmitButton
        className="submit-navy"
        busy={busy}
        ready={ready}
        busyLabel="Đang gửi…"
        hint={length === 0 ? "Nhập nội dung để gửi." : `Thêm ${MIN_CHARS - length} ký tự nữa để gửi.`}
        hintId="fb-hint"
      >
        Gửi góp ý
      </SubmitButton>
      {confirming && (
        <ConfirmDialog
          title="Gửi góp ý này?"
          confirmLabel="Gửi"
          busyLabel="Đang gửi…"
          busy={busy}
          tone="primary"
          done={
            sent ? (
              <>
                <span className="done-main">Đã gửi góp ý tới quản trị viên</span>
                <span className="done-thanks">Cảm ơn bạn nhé!!!</span>
              </>
            ) : undefined
          }
          onConfirm={() => void send()}
          onCancel={closeDialog}
        >
          <p className="muted">
            Loại: <strong>{SITE_FEEDBACK_KIND_LABELS[kind]}</strong>
          </p>
          <p className="confirm-quote">{content.trim()}</p>
          <p className="muted">Góp ý gửi tới quản trị viên, gửi rồi không sửa được.</p>
        </ConfirmDialog>
      )}
    </form>
  );
}
