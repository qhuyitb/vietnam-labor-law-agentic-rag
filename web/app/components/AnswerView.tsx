import { Fragment } from "react";

import { OUTCOME_LABELS } from "@/lib/labels.ts";
import { citationLabel, parseMarkdown, type Span } from "@/lib/markdown.ts";
import type { Answer, Citation } from "@/lib/types.ts";

type OnCite = (index: number) => void;

function Spans({ spans, onCite }: { spans: Span[]; onCite: OnCite }) {
  return spans.map((s, i) => {
    const inner = s.bold ? <strong>{s.text}</strong> : s.text;
    if (s.kind === "text") return <Fragment key={i}>{inner}</Fragment>;
    return (
      <button
        key={i}
        type="button"
        className="cite-inline"
        onClick={() => onCite(s.index)}
        title="Xem căn cứ pháp lý"
      >
        {inner}
      </button>
    );
  });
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

// Bốn outcome hiển thị khác nhau. Chỗ nhắc "Điều N" khớp một trích dẫn thành thẻ bấm được; dưới câu
// trả lời là hàng thẻ của mọi trích dẫn. Bấm thẻ mở panel Căn cứ pháp lý ở bên phải.
export function AnswerView({
  answer,
  onCite,
  activeIndex = null,
}: {
  answer: Answer;
  onCite: OnCite;
  activeIndex?: number | null;
}) {
  const seconds = (answer.latency_ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 });
  // outcome null: lượt cũ lưu không kèm Answer, chỉ có chữ trơn, nên không gắn nhãn
  const outcome = answer.outcome;
  const body = outcome === "clarify" ? (answer.clarify_question ?? answer.final_answer) : answer.final_answer;
  return (
    <div className={`answer outcome-${outcome ?? "none"}`}>
      {outcome && (
        <div className="answer-label">
          {OUTCOME_LABELS[outcome]}
          {answer.latency_ms > 0 && <span className="muted"> · {seconds} giây</span>}
        </div>
      )}

      {body && <Markdown text={body} citations={answer.citations} onCite={onCite} />}
      {outcome === "clarify" && (
        <p className="muted small">
          {answer.awaiting_reply
            ? "Hệ thống đang chờ bạn bổ sung thông tin để tìm tiếp."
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

      {answer.citations.length > 0 && (
        <div className="cite-row" aria-label="Căn cứ pháp lý">
          {answer.citations.map((c, i) => (
            <button
              // Một đoạn có thể được trích hai lần với hai câu nguyên văn khác nhau
              key={`${c.passage_id}-${i}`}
              type="button"
              className={i === activeIndex ? "cite-badge active" : "cite-badge"}
              onClick={() => onCite(i)}
              title={c.citation}
            >
              {citationLabel(c)}
            </button>
          ))}
        </div>
      )}

      <Warnings items={answer.warnings} />
    </div>
  );
}
