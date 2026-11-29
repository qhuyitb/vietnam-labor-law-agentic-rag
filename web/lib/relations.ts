// Trình bày văn bản liên quan và nguyên văn một Điều ở trang /documents/[docId] (review #133, W8)

import type { Relation } from "./types.ts";

// Loại quan hệ người đọc luật cần trước (nhãn là `label_vi` của bảng mã referenceType, vbpl/vocab.py),
// theo thứ tự hiện. Chiều `in`: văn bản khác tác động lên văn bản đang xem; `out`: văn bản đang xem
// tác động lên văn bản khác.
const MAIN: readonly { label: string; in: string; out: string }[] = [
  {
    label: "Văn bản được quy định chi tiết, hướng dẫn thi hành",
    in: "Văn bản quy định chi tiết, hướng dẫn văn bản này",
    out: "Văn bản này quy định chi tiết, hướng dẫn",
  },
  {
    label: "Văn bản được sửa đổi bổ sung",
    in: "Văn bản sửa đổi, bổ sung văn bản này",
    out: "Văn bản này sửa đổi, bổ sung",
  },
  { label: "Văn bản được thay thế", in: "Văn bản thay thế văn bản này", out: "Văn bản này thay thế" },
  { label: "Văn bản bị bãi bỏ", in: "Văn bản bãi bỏ văn bản này", out: "Văn bản này bãi bỏ" },
];

// Quan hệ ít giá trị khi tra luật: thu gọn vào một mục đóng sẵn
const MINOR = new Set(["Căn cứ ban hành", "Văn bản được dẫn chiếu", "Văn bản được công bố"]);

export interface RelationGroup {
  key: string;
  title: string;
  // Văn bản có trong kho (bấm mở được) và văn bản ngoài kho (chỉ có số hiệu, tên)
  inCorpus: Relation[];
  outside: Relation[];
}

export interface GroupedRelations {
  main: RelationGroup[];
  minor: RelationGroup[];
}

function title(r: Relation): string {
  const known = MAIN.find((m) => m.label === r.label);
  if (known) return r.direction === "in" ? known.in : known.out;
  return `${r.direction === "out" ? "Văn bản này tác động lên" : "Bị tác động bởi"} · ${r.label}`;
}

function rank(g: RelationGroup, first: Relation): number {
  const i = MAIN.findIndex((m) => m.label === first.label);
  // Bốn loại chính, chiều `in` trước `out`; loại khác (đình chỉ, tạm ngưng, hợp nhất...) xếp sau
  if (i >= 0) return (first.direction === "in" ? 0 : MAIN.length) + i;
  return 2 * MAIN.length + (g.inCorpus.length > 0 ? 0 : 1);
}

// Nhóm theo (loại, chiều); nhóm chính xếp theo mức quan trọng, nhóm phụ (căn cứ ban hành, dẫn chiếu,
// công bố) tách riêng để thu gọn. Trong mỗi nhóm giữ thứ tự nhận được.
export function groupRelations(relations: readonly Relation[]): GroupedRelations {
  const groups = new Map<string, { g: RelationGroup; first: Relation }>();
  for (const r of relations) {
    const key = `${r.direction}|${r.label}`;
    let entry = groups.get(key);
    if (!entry) {
      entry = { g: { key, title: title(r), inCorpus: [], outside: [] }, first: r };
      groups.set(key, entry);
    }
    (r.in_corpus ? entry.g.inCorpus : entry.g.outside).push(r);
  }
  const all = [...groups.values()];
  const main = all
    .filter((e) => !MINOR.has(e.first.label))
    .sort((a, b) => rank(a.g, a.first) - rank(b.g, b.first))
    .map((e) => e.g);
  const minor = all.filter((e) => MINOR.has(e.first.label)).map((e) => e.g);
  return { main, minor };
}

export type ArticleBlock = { kind: "text" | "clause" | "point"; text: string };

// Nguyên văn một Điều thành từng khối: bỏ dòng tiêu đề "Điều N. ..." ở đầu (đã có ở tiêu đề mục),
// Khoản ("1. ...") và Điểm ("a) ...") mỗi cái một khối để hiện thành danh sách
export function articleBlocks(text: string, number: string | null): ArticleBlock[] {
  const lines = text
    .replace(/\r\n?/g, "\n")
    .split("\n")
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length > 0 && number && new RegExp(`^Điều\\s+${number}\\b`, "u").test(lines[0])) {
    lines.shift();
  }
  return lines.map((l) => ({
    kind: /^\d+[a-zđ]?\.\s/u.test(l) ? "clause" : /^[a-zđ]\)\s/u.test(l) ? "point" : "text",
    text: l,
  }));
}
