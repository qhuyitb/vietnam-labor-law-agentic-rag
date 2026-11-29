"use client";

import { useState, type FormEvent } from "react";

import { errorMessage, sendSiteFeedback } from "@/lib/api.ts";
import { SITE_FEEDBACK_KIND_LABELS } from "@/lib/labels.ts";
import type { SiteFeedbackKind } from "@/lib/types.ts";

import { useAuth } from "../AuthProvider";
import { SubmitButton } from "../SubmitButton";

const KINDS = Object.keys(SITE_FEEDBACK_KIND_LABELS) as SiteFeedbackKind[];
// Nội dung ngắn hơn thì nút gửi khóa lại (trước đây bấm được rồi mới báo lỗi "quá ngắn")
const MIN_CHARS = 5;

// Góp ý chung về hệ thống. Tài khoản đã đăng nhập không cần điền email.
//
// Nút gửi dùng SubmitButton: sẵn sàng, đang gửi, khóa khi nội dung chưa đủ (có dòng nói còn thiếu gì).
export function SiteFeedbackForm() {
  const { user } = useAuth();
  const [kind, setKind] = useState<SiteFeedbackKind>("bug");
  const [content, setContent] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const length = content.trim().length;
  const ready = length >= MIN_CHARS;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    if (!ready) {
      return setNotice({ ok: false, text: "Nội dung góp ý quá ngắn." });
    }
    setBusy(true);
    setNotice(null);
    try {
      await sendSiteFeedback(kind, content.trim(), user ? "" : email);
      setContent("");
      setNotice({ ok: true, text: "Đã gửi góp ý tới quản trị viên. Cảm ơn bạn." });
    } catch (err) {
      setNotice({ ok: false, text: errorMessage(err) });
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
              onChange={() => setKind(k)}
            />
            <span>{SITE_FEEDBACK_KIND_LABELS[k]}</span>
          </label>
        ))}
      </fieldset>
      <label htmlFor="fb-content">Nội dung</label>
      <textarea
        id="fb-content"
        value={content}
        onChange={(e) => setContent(e.target.value)}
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
    </form>
  );
}
