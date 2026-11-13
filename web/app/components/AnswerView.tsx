import { Fragment } from "react";

import { appliedLaw } from "@/lib/format.ts";
import { OUTCOME_LABELS } from "@/lib/labels.ts";
import { parseMarkdown, type Span } from "@/lib/markdown.ts";
import type { Answer, Citation } from "@/lib/types.ts";

type OnCite = (index: number) => void;

// Chỗ nhắc "Điều N" khớp một trích dẫn: giữ nguyên chữ, thêm số chỉ mục [n] nhỏ ngay sau để bấm mở
// đúng thẻ trong bảng Căn cứ pháp lý (danh sách nguồn chỉ hiện đầy đủ ở một chỗ là bảng đó)
function Spans({ spans, onCite }: { spans: Span[]; onCite: OnCite }) {
  return spans.map((s, i) => {
    const inner = s.bold ? <strong>{s.text}</strong> : s.text;
    if (s.kind === "text") return <Fragment key={i}>{inner}</Fragment>;
    return (
      <Fragment key={i}>
        {inner}
        <CiteNumber index={s.index} onCite={onCite} />
      </Fragment>
    );
  });
}

function CiteNumber({ index, onCite }: { index: number; onCite: OnCite }) {
  return (
    <button
      type="button"
      className="cite-num"
      onClick={() => onCite(index)}
      aria-label={`Xem căn cứ số ${index + 1}`}
    >
      [{index + 1}]
    </button>
  );
}

// Câu trả lời dạng Markdown an toàn: dựng phần tử React từ cấu trúc, không chèn HTML
function Markdown({
  text,
  citations,
  onCite,
}: {
  text: string;
  citations: readonly Citation[];
  onCite: OnCite;
}) {
  return (
    <div className="answer-text">
      {parseMarkdown(text, citations).map((b, i) => {
        if (b.kind === "p") {
          return (
            <p key={i}>
              {b.lines.map((line, j) => (
                <Fragment key={j}>
                  {j > 0 && <br />}
                  <Spans spans={line} onCite={onCite} />
                </Fragment>
              ))}
            </p>
          );
        }
        const items = b.items.map((spans, j) => (
          <li key={j}>
            <Spans spans={spans} onCite={onCite} />
          </li>
        ));
        return b.kind === "ul" ? (
          <ul key={i}>{items}</ul>
        ) : (
          <ol key={i} start={b.start}>
            {items}
          </ol>
        );
      })}
    </div>
  );
}

function Warnings({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="warnings">
      <strong>Lưu ý</strong>
      <ul>
        {items.map((w, i) => (
          <li key={i}>{w}</li>
        ))}
      </ul>
    </div>
  );
}

// Bốn outcome hiển thị khác nhau. Dòng meta dành cho thông tin giúp tin câu trả lời (thời điểm áp
// dụng, số trích dẫn đã kiểm); nhãn kết quả chỉ hiện khi không phải câu trả lời thường. Chỗ nhắc
// "Điều N" khớp một trích dẫn có số [n]; bấm số hoặc dòng "trích dẫn đã kiểm" mở bảng Căn cứ pháp lý.
export function AnswerView({
  answer,
  onCite,
  asOf,
  pending = answer.awaiting_reply,
  superseded = false,
}: {
  answer: Answer;
  onCite: OnCite;
  // Từ bước `intake` của lượt này; undefined khi không có các bước
  asOf?: string | null;
  // Lượt này đang là câu hệ thống chờ người dùng bổ sung
  pending?: boolean;
  // Đã có tin nhắn sau lượt này (người dùng đã bổ sung hoặc hỏi tiếp)
  superseded?: boolean;
}) {
  // outcome null: lượt cũ lưu không kèm Answer, chỉ có chữ trơn, nên không gắn nhãn
  const outcome = answer.outcome;
  const body = outcome === "clarify" ? (answer.clarify_question ?? answer.final_answer) : answer.final_answer;
  const total = answer.citations.length;
  const verified = answer.citations.filter((c) => c.verified).length;
  const applied = outcome === "answered" || outcome === "no_basis" ? appliedLaw(asOf) : null;
  const showLabel = outcome !== null && outcome !== "answered";
  return (
    <div className={`answer outcome-${outcome ?? "none"}`}>
      {(showLabel || applied || total > 0) && (
        <div className="answer-meta">
          {showLabel && <span className="answer-label">{OUTCOME_LABELS[outcome]}</span>}
          {applied && <span>{applied}</span>}
          {total > 0 && (
            <button type="button" className="link-button meta-cites" onClick={() => onCite(0)}>
              {verified}/{total} trích dẫn đã kiểm
            </button>
          )}
        </div>
      )}

      {body && <Markdown text={body} citations={answer.citations} onCite={onCite} />}
      {outcome === "clarify" && (
        <p className="muted small">
          {pending
            ? "Hệ thống đang chờ bạn bổ sung thông tin để tìm tiếp."
            : superseded
              ? "Đã bổ sung ở tin nhắn tiếp theo."
              : "Bạn trả lời bằng tin nhắn tiếp theo để hệ thống tìm lại."}
        </p>
      )}

      {outcome === "no_basis" && answer.related_docs.length > 0 && (
        <div className="related">
          <strong>Văn bản liên quan trong kho</strong>
          <ul>
            {answer.related_docs.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </div>
      )}

      <Warnings items={answer.warnings} />
    </div>
  );
}
