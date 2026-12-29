import Link from "next/link";
import { Fragment } from "react";

import { appliedLaw, formatNumber } from "@/lib/format.ts";
import { OUTCOME_LABELS } from "@/lib/labels.ts";
import { parseMarkdown, type Span } from "@/lib/markdown.ts";
import type { Answer, Calculation, Citation, MissingDoc, RelatedDoc } from "@/lib/types.ts";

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

const ANSWER_WARNING_PREFIXES = [
  "Câu hỏi chỉ nêu",
  "không có văn bản nào có hiệu lực",
  "đã được thay thế",
  "văn bản được hỏi bị bộ lọc hiệu lực ẩn",
  "câu trả lời có thể chưa đầy đủ",
  "đã loại ",
  "câu trả lời nhắc Điều",
  "câu trả lời không trích đoạn chứa công thức",
  "câu trả lời chưa đạt",
  "câu trả lời không còn trích dẫn",
];

function AnswerWarnings({ items }: { items: string[] }) {
  const visible = items.filter((warning) =>
    ANSWER_WARNING_PREFIXES.some((prefix) => warning.startsWith(prefix)),
  );
  if (visible.length === 0) return null;
  return (
    <div className="warnings">
      <strong>Lưu ý</strong>
      <ul>
        {visible.map((warning, index) => (
          <li key={index}>{warning}</li>
        ))}
      </ul>
    </div>
  );
}

// Phép tính của tool calculate: công thức, giá trị đầu vào, kết quả và Điều luật chứa công thức để
// người dùng tự kiểm (review #129)
function Calculations({ items }: { items: Calculation[] }) {
  if (items.length === 0) return null;
  return (
    <div className="calculations">
      <strong>Phép tính</strong>
      <ul>
        {items.map((c, i) => (
          <li key={i}>
            <code>{c.expression}</code>
            {Object.keys(c.inputs).length > 0 && (
              <span className="muted">
                {" "}
                với{" "}
                {Object.entries(c.inputs)
                  .map(([k, v]) => `${k} = ${formatNumber(v)}`)
                  .join(", ")}
              </span>
            )}{" "}
            = <strong>{c.result}</strong>
            {c.citation && <span className="muted small"> (theo {c.citation})</span>}
          </li>
        ))}
      </ul>
    </div>
  );
}

function docName(d: { doc_num: string | null; title: string | null }, fallback = ""): string {
  if (d.doc_num && d.title) return `${d.title} ${d.doc_num}`;
  return d.title || d.doc_num || fallback;
}

// Không có căn cứ: văn bản liên quan trong kho dẫn sang trang văn bản để người dùng tự tra; văn bản
// chưa nạp dẫn ra vbpl.vn, gắn nhãn để không nhầm là căn cứ đã kiểm (review #133 W5)
function NoBasisDocs({ related, missing }: { related: RelatedDoc[]; missing: MissingDoc[] }) {
  if (related.length === 0 && missing.length === 0) return null;
  return (
    <div className="related">
      {related.length > 0 && (
        <>
          <strong>Văn bản liên quan trong kho</strong>
          <ul>
            {related.map((d, i) => (
              <li key={d.doc_id ?? i}>
                {d.doc_id ? (
                  <Link href={`/documents/${encodeURIComponent(d.doc_id)}`}>{docName(d, d.doc_id)}</Link>
                ) : (
                  docName(d)
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {missing.length > 0 && (
        <>
          <strong>Văn bản chưa có trong kho</strong>
          <ul>
            {missing.map((m) => (
              <li key={m.url}>
                <a href={m.url} target="_blank" rel="noopener noreferrer">
                  {docName(m, m.ref)}
                </a>{" "}
                <span className="badge tone-unknown">chưa có trong kho</span>
              </li>
            ))}
          </ul>
        </>
      )}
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
  // Từ bước `intake` của lượt này; undefined khi không có các bước. Chỉ dùng khi câu trả lời không
  // có `as_of` (backend cũ, hoặc câu lưu trước khi có trường này)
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
  const applied =
    outcome === "answered" || outcome === "no_basis"
      ? appliedLaw(answer.as_of ?? asOf, answer.as_of ? answer.as_of_precision : null)
      : null;
  const showLabel =
    outcome !== null &&
    outcome !== "answered" &&
    !(outcome === "refused" && answer.refuse_kind === "chitchat");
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

      {outcome !== "clarify" && <Calculations items={answer.calculations ?? []} />}

      {outcome === "no_basis" && (
        <NoBasisDocs related={answer.related_docs} missing={answer.missing_docs ?? []} />
      )}
      <AnswerWarnings items={answer.warnings} />
    </div>
  );
}
