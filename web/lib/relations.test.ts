import assert from "node:assert/strict";
import { test } from "node:test";

import { articleBlocks, groupRelations } from "./relations.ts";
import type { Relation } from "./types.ts";

const rel = (direction: "in" | "out", label: string, in_corpus = true, id = "1"): Relation => ({
  direction,
  label,
  group: "genealogy",
  other_doc_id: id,
  other_doc_num: `${id}/2020/NĐ-CP`,
  other_title: null,
  in_corpus,
});

test("quan hệ: hướng dẫn, sửa đổi, thay thế, bãi bỏ lên đầu; căn cứ ban hành thu gọn", () => {
  const { main, minor } = groupRelations([
    rel("in", "Căn cứ ban hành", true, "1"),
    rel("in", "Căn cứ ban hành", false, "2"),
    rel("out", "Văn bản được sửa đổi bổ sung", true, "3"),
    rel("in", "Văn bản được sửa đổi bổ sung", true, "4"),
    rel("in", "Văn bản được quy định chi tiết, hướng dẫn thi hành", false, "5"),
    rel("in", "Văn bản được quy định chi tiết, hướng dẫn thi hành", true, "6"),
    rel("in", "Văn bản được dẫn chiếu", true, "7"),
  ]);
  assert.deepEqual(
    main.map((g) => g.title),
    [
      "Văn bản quy định chi tiết, hướng dẫn văn bản này",
      "Văn bản sửa đổi, bổ sung văn bản này",
      "Văn bản này sửa đổi, bổ sung",
    ],
  );
  // Văn bản ngoài kho tách riêng trong nhóm
  assert.deepEqual(
    [main[0].inCorpus.map((r) => r.other_doc_id), main[0].outside.map((r) => r.other_doc_id)],
    [["6"], ["5"]],
  );
  assert.deepEqual(
    minor.map((g) => [g.title, g.inCorpus.length, g.outside.length]),
    [
      ["Bị tác động bởi · Căn cứ ban hành", 1, 1],
      ["Bị tác động bởi · Văn bản được dẫn chiếu", 1, 0],
    ],
  );
});

test("nguyên văn Điều: bỏ tiêu đề lặp, tách Khoản và Điểm", () => {
  const text =
    "Điều 25. Thời gian thử việc\nThời gian thử việc do hai bên thỏa thuận:\n1. Không quá 180 ngày;\n2. Không quá 60 ngày:\na) đối với công việc A;\nb) đối với công việc B.";
  assert.deepEqual(
    articleBlocks(text, "25").map((b) => b.kind),
    ["text", "clause", "clause", "point", "point"],
  );
  assert.equal(articleBlocks(text, "25")[0].text, "Thời gian thử việc do hai bên thỏa thuận:");
  // Dòng đầu không phải tiêu đề của chính Điều đó thì giữ
  assert.equal(articleBlocks("Điều 26. Lương thử việc", "25")[0].text, "Điều 26. Lương thử việc");
});
