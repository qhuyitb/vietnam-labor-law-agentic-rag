// Đọc một phần nhỏ Markdown của câu trả lời (đoạn văn, gạch đầu dòng, danh sách đánh số, chữ đậm)
// thành cấu trúc dữ liệu để React dựng phần tử. Không sinh HTML, nên chữ trong câu trả lời không bao
// giờ chạy thành mã. Đồng thời gắn chỗ nhắc "Điều N" / "Khoản K Điều N" với trích dẫn tương ứng để
// hiện thành thẻ bấm được.

import type { Citation } from "./types.ts";

export type Span =
  | { kind: "text"; text: string; bold: boolean }
  // `index`: vị trí trong `answer.citations`
  | { kind: "cite"; text: string; bold: boolean; index: number };

export type Block =
  | { kind: "p"; lines: Span[][] }
  | { kind: "ul"; items: Span[][] }
  | { kind: "ol"; items: Span[][]; start: number };

const BULLET = /^\s*[-*•+]\s+(.*)$/;
const NUMBERED = /^\s*(\d{1,3})[.)]\s+(.*)$/;
const HEADING = /^\s*#{1,6}\s+(.*)$/;

// "**đậm**" và "__đậm__"; dấu ** lẻ để nguyên
function boldParts(text: string): { text: string; bold: boolean }[] {
  const out: { text: string; bold: boolean }[] = [];
  const re = /\*\*(.+?)\*\*|__(.+?)__/g;
  let last = 0;
  for (let m = re.exec(text); m; m = re.exec(text)) {
    if (m.index > last) out.push({ text: text.slice(last, m.index), bold: false });
    out.push({ text: m[1] ?? m[2], bold: true });
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push({ text: text.slice(last), bold: false });
  return out;
}

// "Khoản 2 Điều 22", "khoản 2, Điều 22", "Điều 22" (có thể kèm chữ cái: "Điều 7a")
const PROVISION = /(?:(?:khoản)\s+(\d+)\s*,?\s*)?điều\s+(\d+[a-zđ]?)\b/giu;

// Số hiệu văn bản ("45/2019/QH14", "145/2020/NĐ-CP") và loại văn bản nhắc ngay sau "Điều N"
const DOC_NUM = /\d{1,4}\/\d{4}\/[\p{L}\d-]+/u;
const DOC_KIND = /^\s*,?\s*(?:của\s+|tại\s+)?(bộ luật|luật|nghị định|thông tư|nghị quyết|quyết định)/iu;

// Trích dẫn ứng với một chỗ nhắc "Điều N" (ưu tiên cùng Khoản), hoặc null khi không chắc. Bấm
// nhầm căn cứ tệ hơn không có thẻ (hàng thẻ dưới câu trả lời vẫn đủ), nên chỉ gắn khi:
// - số Điều đó chỉ thuộc một văn bản trong các trích dẫn (nhiều văn bản cùng có Điều N thì không đoán);
// - `after` (chữ ngay sau chỗ nhắc, tới hết mệnh đề) không nhắc số hiệu hay loại văn bản khác.
export function findCitation(
  citations: readonly Citation[],
  article: string,
  clause: string | null,
  after = "",
): number | null {
  const same = (a: string | null) => (a ?? "").toLowerCase() === article.toLowerCase();
  const matches = citations.flatMap((c, i) => (same(c.article_number) ? [i] : []));
  if (matches.length === 0) return null;
  if (new Set(matches.map((i) => citations[i].doc_id)).size > 1) return null;

  const cited = citations[matches[0]];
  const tail = after.split(/[.;\n]/)[0].slice(0, 80);
  const num = DOC_NUM.exec(tail)?.[0];
  if (num && cited.doc_num && num.toLowerCase() !== cited.doc_num.toLowerCase()) return null;
  const kind = DOC_KIND.exec(tail)?.[1]?.toLowerCase();
  if (kind && !(cited.citation ?? "").toLowerCase().includes(kind)) return null;

  if (clause) {
    const exact = matches.find((i) => citations[i].clause_number === clause);
    if (exact !== undefined) return exact;
  }
  return matches[0];
}

export function linkCitations(
  text: string,
  bold: boolean,
  citations: readonly Citation[],
): Span[] {
  if (citations.length === 0) return text ? [{ kind: "text", text, bold }] : [];
  const out: Span[] = [];
  let last = 0;
  for (const m of text.matchAll(PROVISION)) {
    const start = m.index ?? 0;
    const after = text.slice(start + m[0].length);
    const index = findCitation(citations, m[2], m[1] ?? null, after);
    if (index === null) continue;
    if (start > last) out.push({ kind: "text", text: text.slice(last, start), bold });
    out.push({ kind: "cite", text: m[0], bold, index });
    last = start + m[0].length;
  }
  if (last < text.length) out.push({ kind: "text", text: text.slice(last), bold });
  return out;
}

export function parseInline(text: string, citations: readonly Citation[] = []): Span[] {
  return boldParts(text).flatMap((p) => linkCitations(p.text, p.bold, citations));
}

export function parseMarkdown(text: string, citations: readonly Citation[] = []): Block[] {
  const blocks: Block[] = [];
  const inline = (s: string) => parseInline(s, citations);
  for (const raw of text.replace(/\r\n?/g, "\n").split("\n")) {
    const line = raw.trimEnd();
    const last = blocks[blocks.length - 1];
    if (!line.trim()) {
      blocks.push({ kind: "p", lines: [] }); // dòng trống kết thúc khối đang mở
      continue;
    }
    const bullet = BULLET.exec(line);
    const numbered = bullet ? null : NUMBERED.exec(line);
    if (bullet) {
      if (last?.kind === "ul") last.items.push(inline(bullet[1]));
      else blocks.push({ kind: "ul", items: [inline(bullet[1])] });
      continue;
    }
    if (numbered) {
      if (last?.kind === "ol") last.items.push(inline(numbered[2]));
      else blocks.push({ kind: "ol", items: [inline(numbered[2])], start: Number(numbered[1]) });
      continue;
    }
    // Tiêu đề Markdown hiện như một dòng chữ đậm
    const heading = HEADING.exec(line);
    const spans = heading ? inline(`**${heading[1]}**`) : inline(line.trim());
    // Dòng liền nhau là một đoạn (giữ xuống dòng); sau danh sách thì mở đoạn mới
    if (last?.kind === "p") last.lines.push(spans);
    else blocks.push({ kind: "p", lines: [spans] });
  }
  return blocks.filter((b) => (b.kind === "p" ? b.lines.length > 0 : b.items.length > 0));
}

// Nhãn ngắn của một trích dẫn cho thẻ: "Khoản 2 Điều 22, 45/2019/QH14"
export function citationLabel(c: Citation): string {
  const where = [c.clause_number && `Khoản ${c.clause_number}`, c.article_number && `Điều ${c.article_number}`]
    .filter(Boolean)
    .join(" ");
  const label = [where, c.doc_num].filter(Boolean).join(", ");
  return label || c.citation || c.passage_id;
}
