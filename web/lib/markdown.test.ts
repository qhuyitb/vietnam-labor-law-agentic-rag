import assert from "node:assert/strict";
import { test } from "node:test";

import { citationLabel, findCitation, parseInline, parseMarkdown } from "./markdown.ts";
import type { Citation } from "./types.ts";

function cite(
  article: string | null,
  clause: string | null,
  docNum = "45/2019/QH14",
  docId = "139264",
  docName = "Bộ luật Lao động",
): Citation {
  return {
    passage_id: `${docId}:${article}:${clause}`,
    doc_id: docId,
    citation: `Điều ${article} ${docName} ${docNum}`,
    doc_num: docNum,
    article_number: article,
    clause_number: clause,
    quote: "nguyên văn",
    source_url: null,
    verified: true,
  };
}

const text = (s: { text: string }[]) => s.map((x) => x.text).join("");

test("đoạn văn, gạch đầu dòng, danh sách đánh số", () => {
  const blocks = parseMarkdown("Mở đầu\ndòng hai\n\n- một\n* hai\n\n3. ba\n4) bốn\nKết");
  assert.deepEqual(
    blocks.map((b) => b.kind),
    ["p", "ul", "ol", "p"],
  );
  const [p, ul, ol] = blocks;
  assert.equal(p.kind === "p" && p.lines.map(text).join("|"), "Mở đầu|dòng hai");
  assert.equal(ul.kind === "ul" && ul.items.map(text).join("|"), "một|hai");
  assert.ok(ol.kind === "ol" && ol.start === 3 && ol.items.length === 2);
});

test("chữ đậm; dấu ** lẻ để nguyên; không sinh HTML", () => {
  assert.deepEqual(parseInline("a **b** c"), [
    { kind: "text", text: "a ", bold: false },
    { kind: "text", text: "b", bold: true },
    { kind: "text", text: " c", bold: false },
  ]);
  assert.equal(text(parseInline("5 ** 2")), "5 ** 2");
  const [b] = parseMarkdown("<script>alert(1)</script>");
  assert.equal(b.kind === "p" && text(b.lines[0]), "<script>alert(1)</script>");
});

test("tiêu đề Markdown thành dòng đậm", () => {
  const [b] = parseMarkdown("## Kết luận");
  assert.deepEqual(b.kind === "p" && b.lines[0], [{ kind: "text", text: "Kết luận", bold: true }]);
});

test("gắn chỗ nhắc Điều/Khoản với trích dẫn", () => {
  const cites = [cite("98", "1"), cite("98", "3"), cite("25", null)];
  const spans = parseInline("Theo khoản 3 Điều 98 và Điều 25, còn Điều 7 thì không.", cites);
  assert.deepEqual(
    spans.filter((s) => s.kind === "cite").map((s) => [s.text, s.kind === "cite" && s.index]),
    [
      ["khoản 3 Điều 98", 1],
      ["Điều 25", 2],
    ],
  );
  assert.equal(text(spans), "Theo khoản 3 Điều 98 và Điều 25, còn Điều 7 thì không.");
});

test("chọn trích dẫn: đúng Khoản trước, không có Khoản thì lấy Điều", () => {
  const cites = [cite("98", "1"), cite("98", "3")];
  assert.equal(findCitation(cites, "98", "3"), 1);
  assert.equal(findCitation(cites, "98", "9"), 0);
  assert.equal(findCitation(cites, "98", null), 0);
  assert.equal(findCitation(cites, "12", null), null);
});

test("nhãn thẻ trích dẫn", () => {
  assert.equal(citationLabel(cite("22", "2")), "Khoản 2 Điều 22, 45/2019/QH14");
  assert.equal(citationLabel(cite("25", null)), "Điều 25, 45/2019/QH14");
  // Không có số Điều và số hiệu (ví dụ trích một phụ lục): lấy nguyên nhãn của backend
  assert.equal(citationLabel({ ...cite(null, null, ""), citation: "Phụ lục I" }), "Phụ lục I");
});

const decree = (article: string) =>
  cite(article, null, "145/2020/NĐ-CP", "145", "Nghị định quy định chi tiết");
const linked = (spans: ReturnType<typeof parseInline>) =>
  spans.filter((s) => s.kind === "cite").map((s) => s.text);

test("không gắn thẻ khi cùng số Điều thuộc nhiều văn bản", () => {
  const cites = [cite("98", null), decree("98")];
  assert.deepEqual(linked(parseInline("Theo Điều 98 thì người lao động được trả thêm.", cites)), []);
  assert.equal(findCitation(cites, "98", null), null);
});

test("không gắn thẻ khi số hiệu hoặc loại văn bản nhắc kèm không khớp trích dẫn", () => {
  const cites = [decree("98")];
  // Câu trả lời nhắc Điều 98 của Bộ luật, trích dẫn lại là Điều 98 của Nghị định
  assert.deepEqual(linked(parseInline("Điều 98 Bộ luật Lao động quy định như sau.", cites)), []);
  assert.deepEqual(linked(parseInline("Xem Điều 98 của 45/2019/QH14.", cites)), []);
  // Nhắc đúng văn bản thì vẫn gắn
  assert.deepEqual(linked(parseInline("Điều 98 Nghị định 145/2020/NĐ-CP quy định.", cites)), [
    "Điều 98",
  ]);
  // Văn bản khác chỉ được nhắc ở câu sau: không ảnh hưởng chỗ nhắc này
  assert.deepEqual(linked(parseInline("Theo Điều 98. Bộ luật Lao động cũng có quy định.", cites)), [
    "Điều 98",
  ]);
});
