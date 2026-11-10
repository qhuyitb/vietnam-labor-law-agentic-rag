"use client";

import { useState, type FormEvent } from "react";

import { errorMessage, sendSiteFeedback } from "@/lib/api.ts";
import { SITE_FEEDBACK_KIND_LABELS } from "@/lib/labels.ts";
import type { SiteFeedbackKind } from "@/lib/types.ts";

import { useAuth } from "../AuthProvider";

const KINDS = Object.keys(SITE_FEEDBACK_KIND_LABELS) as SiteFeedbackKind[];

// Góp ý chung về hệ thống. Tài khoản đã đăng nhập không cần điền email.
export function SiteFeedbackForm() {
  const { user } = useAuth();
  const [kind, setKind] = useState<SiteFeedbackKind>("bug");
  const [content, setContent] = useState("");
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (content.trim().length < 5) {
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
        <p className="muted small">Gửi với tài khoản {user.email}.</p>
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
      {notice && <p className={notice.ok ? "success" : "error"}>{notice.text}</p>}
      <button type="submit" disabled={busy || !content.trim()}>
        {busy ? "Đang gửi…" : "Gửi góp ý"}
      </button>
    </form>
  );
}
