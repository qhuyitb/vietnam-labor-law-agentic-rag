"use client";

import { useState, type FormEvent } from "react";

import { errorMessage, rateAnswer, unrateAnswer } from "@/lib/api.ts";
import { FEEDBACK_REASON_LABELS } from "@/lib/labels.ts";
import type { AnswerFeedback, FeedbackReason } from "@/lib/types.ts";

import { ThumbDownIcon, ThumbUpIcon } from "./icons";

const REASONS = Object.keys(FEEDBACK_REASON_LABELS) as FeedbackReason[];

// Đánh giá một câu trả lời: "Hữu ích" gửi ngay, "Chưa tốt" mở form chọn lý do và ghi chú. Bấm lại nút đang chọn
// là bỏ đánh giá. Khách cũng đánh giá được (backend kiểm bằng session_id).
export function FeedbackBar({
  answerId,
  sessionId,
  feedback,
  onChange,
}: {
  answerId: number;
  sessionId: string;
  feedback: AnswerFeedback | null;
  onChange: (f: AnswerFeedback | null) => void;
}) {
  const [formOpen, setFormOpen] = useState(false);
  const [reasons, setReasons] = useState<FeedbackReason[]>(feedback?.reasons ?? []);
  const [comment, setComment] = useState(feedback?.comment ?? "");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  async function run(action: () => Promise<AnswerFeedback | null>, thanks: string) {
    setBusy(true);
    setNotice(null);
    try {
      onChange(await action());
      setNotice({ ok: true, text: thanks });
      setFormOpen(false);
    } catch (e) {
      setNotice({ ok: false, text: errorMessage(e) });
    } finally {
      setBusy(false);
    }
  }

  function up() {
    if (feedback?.rating === "up") {
      void run(async () => (await unrateAnswer(answerId, sessionId), null), "Đã bỏ đánh giá.");
    } else {
      void run(() => rateAnswer(answerId, sessionId, "up"), "Cảm ơn bạn đã đánh giá.");
    }
  }

  function down() {
    setNotice(null);
    setReasons(feedback?.rating === "down" ? feedback.reasons : []);
    setComment(feedback?.rating === "down" ? (feedback.comment ?? "") : "");
    setFormOpen((v) => !v);
  }

  function submitDown(e: FormEvent) {
    e.preventDefault();
    void run(
      () => rateAnswer(answerId, sessionId, "down", reasons, comment),
      "Cảm ơn bạn, góp ý đã được gửi tới quản trị viên.",
    );
  }

  const toggle = (r: FeedbackReason) =>
    setReasons((all) => (all.includes(r) ? all.filter((x) => x !== r) : [...all, r]));

  return (
    <div className="feedback">
      <div className="feedback-row">
        <span className="muted small">Câu trả lời có hữu ích không?</span>
        <button
          type="button"
          className={feedback?.rating === "up" ? "icon-button rate active-up" : "icon-button rate"}
          onClick={up}
          disabled={busy}
          aria-pressed={feedback?.rating === "up"}
          aria-label="Hữu ích"
          title="Hữu ích"
        >
          <ThumbUpIcon />
        </button>
        <button
          type="button"
          className={
            feedback?.rating === "down" ? "icon-button rate active-down" : "icon-button rate"
          }
          onClick={down}
          disabled={busy}
          aria-pressed={feedback?.rating === "down"}
          aria-expanded={formOpen}
          aria-label="Chưa tốt"
          title="Chưa tốt"
        >
          <ThumbDownIcon />
        </button>
        {notice && <span className={notice.ok ? "small ok-text" : "small error-text"}>{notice.text}</span>}
      </div>

      {formOpen && (
        <form className="feedback-form" onSubmit={submitDown}>
          <p className="small">Câu trả lời chưa tốt ở đâu? (chọn một hoặc nhiều)</p>
          <div className="reason-chips">
            {REASONS.map((r) => (
              <label key={r} className={reasons.includes(r) ? "chip checked" : "chip"}>
                <input type="checkbox" checked={reasons.includes(r)} onChange={() => toggle(r)} />
                {FEEDBACK_REASON_LABELS[r]}
              </label>
            ))}
          </div>
          <textarea
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            maxLength={1000}
            rows={2}
            placeholder="Ghi chú thêm (không bắt buộc), ví dụ Điều đúng phải là…"
            aria-label="Ghi chú"
          />
          <div className="feedback-actions">
            {feedback?.rating === "down" && (
              <button
                type="button"
                className="secondary"
                disabled={busy}
                onClick={() =>
                  void run(async () => (await unrateAnswer(answerId, sessionId), null), "Đã bỏ đánh giá.")
                }
              >
                Bỏ đánh giá
              </button>
            )}
            <button type="button" className="secondary" onClick={() => setFormOpen(false)}>
              Hủy
            </button>
            <button type="submit" disabled={busy}>
              Gửi đánh giá
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
