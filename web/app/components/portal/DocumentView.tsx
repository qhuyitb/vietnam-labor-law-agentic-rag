"use client";

import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { errorMessage, getArticle, getPublicDocument } from "@/lib/api.ts";
import { formatDate } from "@/lib/format.ts";
import { effectLabel, effectTone, isInferredEvent, validityEventText } from "@/lib/labels.ts";
import { articleBlocks, groupRelations, type RelationGroup } from "@/lib/relations.ts";
import type {
  ArticleSummary,
  ArticleValidityEvent,
  PublicArticle,
  PublicDocumentDetail,
  Relation,
} from "@/lib/types.ts";

import { count } from "../Pager";
import { documentDraft, useOptionalWidget } from "../widget/WidgetProvider";

interface Loaded {
  docId: string;
  doc: PublicDocumentDetail | null;
  error: string | null;
}

// Một văn bản: thông tin, hiệu lực, mục lục Điều (bấm để đọc nguyên văn), văn bản liên quan.
// `?article=98` mở sẵn Điều 98 và cuộn tới, dùng cho link từ thẻ trích dẫn trong khung chat; link cũ
// `?dieu=98` (trước khi đổi URL sang tiếng Anh, #158) vẫn nhận.
export function DocumentView() {
  const docId = decodeURIComponent(String(useParams<{ docId: string }>().docId ?? ""));
  const params = useSearchParams();
  const focus = params.get("article") ?? params.get("dieu");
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
    const el = document.getElementById(`article-${focus}`);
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

  // Báo cho chatbot ở góc màn hình văn bản đang xem (#160): chip "Hỏi về văn bản này" không phải gọi
  // API thêm. Rời trang thì xóa.
  const widget = useOptionalWidget();
  const setPageDocument = widget?.setPageDocument;
  const shown = loaded?.doc && loaded.docId === docId ? loaded.doc : null;
  useEffect(() => {
    if (!setPageDocument || !shown) return;
    setPageDocument({ id: shown.doc_id, docNum: shown.doc_num, title: shown.title, article: focus });
    return () => setPageDocument(null);
  }, [setPageDocument, shown, focus]);

  if (!loaded || loaded.docId !== docId) return <p className="muted">Đang tải văn bản…</p>;
  if (!loaded.doc) {
    return (
      <div className="portal">
        <p className="error">{loaded.error}</p>
        <Link href="/documents">← Quay lại tra cứu</Link>
      </div>
    );
  }
  const doc = loaded.doc;
  const chapters = groupByChapter(doc.articles);

  return (
    <div className="portal doc-view">
      <nav className="breadcrumb small" aria-label="Đường dẫn">
        <Link href="/">Trang chủ</Link> / <Link href="/documents">Tra cứu văn bản</Link> /{" "}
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
          {/* Mở chatbot ở góc và điền sẵn câu hỏi (#160); link /chat?q= cho trường hợp tắt JavaScript */}
          <Link
            href={`/chat?q=${encodeURIComponent(`Văn bản ${doc.doc_num ?? doc.title} quy định những nội dung chính nào?`)}`}
            className="button"
            onClick={(e) => {
              if (!widget) return;
              e.preventDefault();
              widget.openWith(
                documentDraft({ id: doc.doc_id, docNum: doc.doc_num, title: doc.title, article: focus }),
              );
            }}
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
                      id={a.number ? `article-${a.number}` : undefined}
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
                          {t && typeof t !== "string" && (
                            <ValidityEvents events={t.validity_events ?? []} />
                          )}
                          {t && typeof t !== "string" && (
                            <div className="article-text">
                              {articleBlocks(t.text, a.number).map((b, i) => (
                                <p key={i} className={`art-${b.kind}`}>
                                  {b.text}
                                </p>
                              ))}
                            </div>
                          )}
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
            <Relations doc={doc} />
          )}
        </aside>
      </div>
    </div>
  );
}

// Hiệu lực riêng của Điều và từng Khoản, đặt trên nguyên văn để người đọc biết phần nào không còn
// áp dụng trước khi đọc (review #133 W8)
function ValidityEvents({ events }: { events: ArticleValidityEvent[] }) {
  if (events.length === 0) return null;
  return (
    <ul className="validity-events">
      {events.map((e, i) => (
        <li key={i}>
          <span className={`badge tone-${effectTone(e.effect)}`}>{effectLabel(e.effect)}</span>
          <span>
            {validityEventText(e)}
            {e.source_doc_num && (
              <>
                {" "}
                theo{" "}
                {e.source_in_corpus && e.source_doc_id ? (
                  <Link href={`/documents/${encodeURIComponent(e.source_doc_id)}`}>{e.source_doc_num}</Link>
                ) : (
                  e.source_doc_num
                )}
              </>
            )}
            {isInferredEvent(e) && <span className="muted small"> (suy từ văn bản sửa đổi)</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

// Văn bản liên quan theo nhóm: hướng dẫn, sửa đổi, thay thế, bãi bỏ lên đầu; căn cứ ban hành, dẫn
// chiếu, công bố và văn bản ngoài kho thu gọn (review #133)
function Relations({ doc }: { doc: PublicDocumentDetail }) {
  const { main, minor } = groupRelations(doc.relations);
  const minorCount = minor.reduce((n, g) => n + g.inCorpus.length + g.outside.length, 0);
  return (
    <>
      {main.map((g) => (
        <RelationGroupView key={g.key} g={g} />
      ))}
      {minorCount > 0 && (
        <details className="rel-minor">
          <summary>Căn cứ ban hành, văn bản được dẫn chiếu ({count(minorCount)})</summary>
          {minor.map((g) => (
            <RelationGroupView key={g.key} g={g} />
          ))}
        </details>
      )}
      {doc.relation_total > doc.relations.length && (
        <p className="muted small">
          Đang hiện {count(doc.relations.length)}/{count(doc.relation_total)} quan hệ.
        </p>
      )}
    </>
  );
}

function RelationGroupView({ g }: { g: RelationGroup }) {
  return (
    <div className="rel-group">
      <h3>{g.title}</h3>
      {g.inCorpus.length > 0 && (
        <ul className="relations">
          {g.inCorpus.map((r, i) => (
            <li key={`${r.other_doc_id}-${i}`}>
              <RelationItem r={r} />
            </li>
          ))}
        </ul>
      )}
      {g.outside.length > 0 && (
        <details className="rel-outside">
          <summary>{count(g.outside.length)} văn bản ngoài kho</summary>
          <ul className="relations">
            {g.outside.map((r, i) => (
              <li key={`${r.other_doc_id}-${i}`}>
                <RelationItem r={r} />
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function RelationItem({ r }: { r: Relation }) {
  return (
    <>
      {r.in_corpus ? (
        <Link href={`/documents/${encodeURIComponent(r.other_doc_id)}`}>
          {r.other_doc_num ?? r.other_doc_id}
        </Link>
      ) : (
        <span>{r.other_doc_num ?? r.other_doc_id}</span>
      )}
      {r.other_title && <span className="muted"> – {r.other_title}</span>}
    </>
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
