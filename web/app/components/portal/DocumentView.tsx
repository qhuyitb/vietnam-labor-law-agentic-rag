"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { errorMessage, getArticle, getPublicDocument } from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { effectLabel, effectTone, relationDirection } from "@/lib/labels.ts";
import type { ArticleSummary, PublicArticle, PublicDocumentDetail } from "@/lib/types.ts";

import { count } from "../admin/Pager";

interface Loaded {
  docId: string;
  doc: PublicDocumentDetail | null;
  error: string | null;
}

// Một văn bản: thông tin, hiệu lực, mục lục Điều (bấm để đọc nguyên văn), văn bản liên quan.
// `?dieu=98` mở sẵn Điều 98 và cuộn tới, dùng cho link từ thẻ trích dẫn trong khung chat.
export function DocumentView() {
  const docId = decodeURIComponent(String(useParams<{ docId: string }>().docId ?? ""));
  const focus = useSearchParams().get("dieu");
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [texts, setTexts] = useState<Record<string, PublicArticle | string>>({});
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const scrolled = useRef(false);

  async function loadArticle(id: string) {
    try {
      const a = await getArticle(id);
      setTexts((t) => ({ ...t, [id]: a }));
    } catch (e) {
      setTexts((t) => ({ ...t, [id]: errorMessage(e) }));
    }
  }

  useEffect(() => {
    let current = true;
    getPublicDocument(docId).then(
      (doc) => {
        if (!current) return;
        setLoaded({ docId, doc, error: null });
        const target = focus ? doc.articles.find((a) => a.number === focus) : undefined;
        if (target) {
          setOpen({ [target.article_id]: true });
          void loadArticle(target.article_id);
        }
      },
      (e: unknown) => {
        if (current) setLoaded({ docId, doc: null, error: errorMessage(e) });
      },
    );
    return () => {
      current = false;
    };
  }, [docId, focus]);

  // Cuộn tới Điều được nhắc trong link một lần, khi mục lục đã hiện
  useEffect(() => {
    if (!focus || scrolled.current || !loaded?.doc) return;
    const el = document.getElementById(`dieu-${focus}`);
    if (el) {
      el.scrollIntoView({ block: "start" });
      scrolled.current = true;
    }
  }, [focus, loaded]);

  function toggle(a: ArticleSummary) {
    const willOpen = !open[a.article_id];
    setOpen((o) => ({ ...o, [a.article_id]: willOpen }));
    if (willOpen && !texts[a.article_id]) void loadArticle(a.article_id);
  }

  if (!loaded || loaded.docId !== docId) return <p className="muted">Đang tải văn bản…</p>;
  if (!loaded.doc) {
    return (
      <div className="portal">
        <p className="error">{loaded.error}</p>
        <Link href="/van-ban">← Quay lại tra cứu</Link>
      </div>
    );
  }
  const doc = loaded.doc;
  const chapters = groupByChapter(doc.articles);

  return (
    <div className="portal doc-view">
      <nav className="breadcrumb small" aria-label="Đường dẫn">
        <Link href="/">Trang chủ</Link> / <Link href="/van-ban">Tra cứu văn bản</Link> /{" "}
        <span>{doc.doc_num ?? doc.doc_id}</span>
      </nav>
      <header className="doc-header">
        <div className="doc-item-top">
          {doc.doc_type && <span className="doc-type">{doc.doc_type}</span>}
          <span className={`badge tone-${effectTone(doc.eff_effect)}`}>
            {effectLabel(doc.eff_effect)}
          </span>
        </div>
        <h1>{doc.title}</h1>
        <dl className="fact-grid">
          <div>
            <dt>Số hiệu</dt>
            <dd>{doc.doc_num ?? "chưa rõ"}</dd>
          </div>
          <div>
            <dt>Cơ quan ban hành</dt>
            <dd>{doc.agency_name ?? "chưa rõ"}</dd>
          </div>
          <div>
            <dt>Ngày ban hành</dt>
            <dd>{doc.issue_date ? formatDate(doc.issue_date) : "chưa rõ"}</dd>
          </div>
          <div>
            <dt>Hiệu lực</dt>
            <dd>
              {doc.eff_from ? `từ ${formatDate(doc.eff_from)}` : "chưa rõ ngày bắt đầu"}
              {doc.eff_to && ` đến ${formatDate(doc.eff_to)}`}
            </dd>
          </div>
          <div>
            <dt>Số Điều</dt>
            <dd>{count(doc.articles.length)}</dd>
          </div>
        </dl>
        <div className="row-actions start">
          <Link
            href={`/hoi-dap?q=${encodeURIComponent(`Văn bản ${doc.doc_num ?? doc.title} quy định những nội dung chính nào?`)}`}
            className="button"
          >
            Hỏi về văn bản này
          </Link>
          {doc.source_url && (
            <a
              href={doc.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="button secondary"
            >
              Bản gốc trên vbpl.vn ↗
            </a>
          )}
        </div>
      </header>

      <div className="doc-layout">
        <section>
          <h2>Nội dung</h2>
          {doc.articles.length === 0 && <p className="muted">Văn bản này chưa tách được Điều.</p>}
          {chapters.map(([chapter, articles]) => (
            <div key={chapter || "_"} className="chapter">
              {chapter && <h3 className="chapter-title">{chapter}</h3>}
              <ul className="article-list">
                {articles.map((a) => {
                  const t = texts[a.article_id];
                  return (
                    <li
                      key={a.article_id}
                      id={a.number ? `dieu-${a.number}` : undefined}
                      className={a.number === focus ? "article focus" : "article"}
                    >
                      <button
                        type="button"
                        className="article-head"
                        onClick={() => toggle(a)}
                        aria-expanded={!!open[a.article_id]}
                      >
                        <span>
                          <strong>Điều {a.number ?? "?"}.</strong> {a.title}
                        </span>
                        {a.eff_effect && a.eff_effect !== "in_force" && (
                          <span className={`badge tone-${effectTone(a.eff_effect)}`}>
                            {effectLabel(a.eff_effect)}
                          </span>
                        )}
                      </button>
                      {open[a.article_id] && (
                        <div className="article-body">
                          {!t && <p className="muted small">Đang tải…</p>}
                          {typeof t === "string" && <p className="error small">{t}</p>}
                          {t && typeof t !== "string" && <p className="article-text">{t.text}</p>}
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </section>

        <aside className="card">
          <h2>Văn bản liên quan ({count(doc.relation_total)})</h2>
          {doc.relations.length === 0 ? (
            <p className="muted small">Không có quan hệ nào.</p>
          ) : (
            <ul className="relations">
              {doc.relations.map((r, i) => (
                <li key={`${r.direction}-${r.other_doc_id}-${r.label}-${i}`}>
                  <span className="muted small">
                    {relationDirection(r.direction)} · {r.label}
                  </span>
                  <div>
                    {r.in_corpus ? (
                      <Link href={`/van-ban/${encodeURIComponent(r.other_doc_id)}`}>
                        {r.other_doc_num ?? r.other_doc_id}
                      </Link>
                    ) : (
                      (r.other_doc_num ?? r.other_doc_id)
                    )}
                    {r.other_title && ` – ${r.other_title}`}
                    {!r.in_corpus && <span className="badge tone-unknown">Ngoài kho</span>}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </div>
  );
}

// Giữ thứ tự Điều, gom các Điều liền nhau cùng Chương
function groupByChapter(articles: ArticleSummary[]): [string, ArticleSummary[]][] {
  const out: [string, ArticleSummary[]][] = [];
  for (const a of articles) {
    const chapter = a.chapter_title ?? "";
    const last = out[out.length - 1];
    if (last && last[0] === chapter) last[1].push(a);
    else out.push([chapter, [a]]);
  }
  return out;
}
