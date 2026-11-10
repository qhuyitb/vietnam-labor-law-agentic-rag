"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { provision, validityTone } from "@/lib/labels.ts";
import type { Citation } from "@/lib/types.ts";

import { CloseIcon } from "./icons";

// US07: panel Căn cứ pháp lý bên phải. Liệt kê trích dẫn của một câu trả lời; thẻ được bấm sáng lên
// và cuộn vào tầm nhìn.
export function CitationPanel({
  citations,
  active,
  onSelect,
  onClose,
}: {
  citations: readonly Citation[];
  active: number | null;
  onSelect: (index: number) => void;
  onClose: () => void;
}) {
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    if (active === null) return;
    list.current
      ?.querySelector<HTMLElement>(`[data-index="${active}"]`)
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [active, citations]);

  return (
    <aside className="citation-panel" aria-label="Căn cứ pháp lý">
      <div className="panel-head">
        <h2>Căn cứ pháp lý</h2>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng panel">
          <CloseIcon />
        </button>
      </div>
      {citations.length === 0 ? (
        <p className="muted small panel-empty">
          Câu trả lời có trích dẫn sẽ hiện căn cứ ở đây. Bấm một thẻ trích dẫn trong câu trả lời để
          xem đoạn luật gốc.
        </p>
      ) : (
        <ol className="panel-list" ref={list}>
          {citations.map((c, i) => (
            <li
              key={`${c.passage_id}-${i}`}
              data-index={i}
              className={i === active ? "panel-card active" : "panel-card"}
              onClick={() => onSelect(i)}
            >
              <CitationCard c={c} />
            </li>
          ))}
        </ol>
      )}
    </aside>
  );
}

function CitationCard({ c }: { c: Citation }) {
  const where = provision(c);
  return (
    <>
      <div className="panel-doc">{c.citation || c.doc_num || c.doc_id}</div>
      <div className="panel-meta">
        {c.doc_num && <span>Số: {c.doc_num}</span>}
        {where && <span>Vị trí: {where}</span>}
      </div>
      <div className="badges">
        {c.validity && (
          <span className={`badge tone-${validityTone(c)}`} title="Hiệu lực của đoạn được trích">
            {c.validity}
          </span>
        )}
        <span className={`badge ${c.verified ? "tone-ok" : "tone-unknown"}`}>
          {c.verified ? "Đã kiểm trích dẫn" : "Chưa kiểm trích dẫn"}
        </span>
      </div>
      {c.quote && <blockquote>{c.quote}</blockquote>}
      <div className="panel-links">
        {/* Mở trang tra cứu ở tab mới để không mất hội thoại đang dở */}
        <Link
          href={`/van-ban/${encodeURIComponent(c.doc_id)}${c.article_number ? `?dieu=${encodeURIComponent(c.article_number)}` : ""}`}
          target="_blank"
          onClick={(e) => e.stopPropagation()}
        >
          Đọc nguyên văn trong kho ↗
        </Link>
        {c.source_url && (
          <a
            href={c.source_url}
            target="_blank"
            rel="noopener noreferrer"
            onClick={(e) => e.stopPropagation()}
          >
            vbpl.vn ↗
          </a>
        )}
      </div>
    </>
  );
}
