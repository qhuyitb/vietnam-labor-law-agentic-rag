"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";

import { validityTone, verifiedFirst } from "@/lib/labels.ts";
import type { Citation } from "@/lib/types.ts";

import { BookIcon, CloseIcon } from "./icons";

// US07: panel Căn cứ pháp lý bên phải, nơi duy nhất hiện đầy đủ trích dẫn của một câu trả lời. Mỗi
// thẻ mang số [n] khớp số trong câu trả lời; thẻ được bấm sáng lên và cuộn vào tầm nhìn. Trích dẫn đã
// kiểm xếp trước, chưa kiểm xếp sau và hiện mờ hơn kèm lời giải thích.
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
        <h2>
          <BookIcon />
          Căn cứ pháp lý
        </h2>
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
          {verifiedFirst(citations).map(({ c, i }) => (
            <li
              key={`${c.passage_id}-${i}`}
              data-index={i}
              className={[
                "panel-card",
                i === active ? "active" : "",
                c.verified ? "" : "unverified",
              ]
                .filter(Boolean)
                .join(" ")}
              onClick={() => onSelect(i)}
            >
              <CitationCard c={c} index={i} />
            </li>
          ))}
        </ol>
      )}
    </aside>
  );
}

function CitationCard({ c, index }: { c: Citation; index: number }) {
  return (
    <>
      {/* Tiêu đề đã gồm vị trí và số hiệu ("Khoản 2 Điều 25 Bộ luật Lao động 45/2019/QH14") */}
      <div className="panel-doc">
        <span className="panel-num">[{index + 1}]</span> {c.citation || c.doc_num || c.doc_id}
      </div>
      <div className="badges">
        {c.validity && (
          <span className={`badge tone-${validityTone(c)}`} title="Hiệu lực của đoạn được trích">
            {c.validity}
          </span>
        )}
        {c.verified && <span className="badge tone-ok">Đã kiểm trích dẫn</span>}
      </div>
      {!c.verified && (
        <p className="unverified-note">
          Chưa kiểm: hệ thống chưa đối chiếu được câu này với nguyên văn, hãy đọc văn bản gốc.
        </p>
      )}
      {c.quote && <blockquote>{c.quote}</blockquote>}
      <div className="panel-links">
        {/* Mở trang tra cứu ở tab mới để không mất hội thoại đang dở */}
        <Link
          href={`/documents/${encodeURIComponent(c.doc_id)}${c.article_number ? `?article=${encodeURIComponent(c.article_number)}` : ""}`}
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
