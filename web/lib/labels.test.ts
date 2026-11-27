import assert from "node:assert/strict";
import { test } from "node:test";

import { appliedLaw, formatDate, formatDateTime, formatNumber } from "./format.ts";
import {
  ADMIN_OUTCOME_LABELS,
  adminOutcomeLabel,
  isInferredEvent,
  provision,
  reasonLabel,
  validityEventText,
  validityTone,
  verifiedFirst,
} from "./labels.ts";
import { describeStep } from "./steps.ts";
import type { Citation } from "./types.ts";

const base: Citation = {
  passage_id: "139264:98:1",
  doc_id: "139264",
  citation: "Khoản 1 Điều 98 Bộ luật Lao động 45/2019/QH14",
  doc_num: "45/2019/QH14",
  article_number: "98",
  clause_number: "1",
  quote: "ít nhất bằng 150%",
  source_url: null,
  verified: true,
};

test("màu hiệu lực: Điều ưu tiên hơn văn bản", () => {
  assert.equal(validityTone({ ...base, eff_effect: "in_force" }), "ok");
  // văn bản hết hiệu lực một phần nhưng Điều này vẫn áp dụng
  assert.equal(validityTone({ ...base, eff_effect: "expired_partial" }), "ok");
  assert.equal(
    validityTone({ ...base, eff_effect: "expired_partial", article_eff_effect: "expired_total" }),
    "bad",
  );
  assert.equal(validityTone({ ...base, article_eff_effect: "expired_partial" }), "warn");
  assert.equal(validityTone({ ...base, eff_effect: "not_yet_in_force" }), "warn");
  assert.equal(validityTone({ ...base, eff_effect: "in_force", superseded: true }), "bad");
  assert.equal(validityTone(base), "unknown");
});

test("vị trí điều khoản và lý do leo thang", () => {
  assert.equal(provision(base), "Điều 98, Khoản 1");
  assert.equal(provision({ ...base, article_number: null, clause_number: null }), "");
  assert.equal(reasonLabel("retrieval_miss"), "Truy xuất trượt");
  assert.equal(reasonLabel("ma_la"), "ma_la");
});

test("mô tả các bước của Agent", () => {
  assert.deepEqual(
    describeStep({
      node: "agent_retrieve",
      tools: [
        { name: "search_legal", args: { query: "làm thêm giờ" }, passages: 5, cached: false },
        { name: "get_document", args: { doc_num: "45/2019/QH14" }, passages: 0, cached: true },
      ],
      tool_call_count: 2,
    }),
    {
      title: "Tra cứu văn bản",
      details: [
        "Tìm theo nội dung “làm thêm giờ” → 5 đoạn",
        "Mở văn bản “45/2019/QH14” → dùng lại kết quả trước",
      ],
    },
  );
  assert.equal(
    describeStep({ node: "grade_context", retrieval_eval: "correct", grade_skipped: true, feedback: null })
      .title,
    "Đánh giá ngữ cảnh: đủ để trả lời (theo điểm xếp hạng)",
  );
  const intake = describeStep({
    node: "intake",
    route_label: "retrieve",
    standalone_question: "Lương tối thiểu vùng I?",
    sub_questions: [],
    as_of: "2024-07-01",
  });
  assert.deepEqual(intake.details, ["Câu hỏi: Lương tối thiểu vùng I?", "Thời điểm áp dụng: 01/07/2024"]);
  assert.equal(describeStep({ node: "finalize", outcome: "no_basis" }).title, "Hoàn tất: Chưa đủ căn cứ");
  assert.equal(
    describeStep({ node: "verify_citations", verified: 2, rejected: 1 }).title,
    "Kiểm tra trích dẫn: 2 đạt, 1 bị loại",
  );
});

test("định dạng ngày giờ; giờ backend không kèm múi giờ là UTC", () => {
  assert.equal(formatDate("2026-10-01"), "01/10/2026");
  assert.equal(formatDateTime("2026-10-30T06:48:17.995035", "Asia/Ho_Chi_Minh"), "30/10/2026 13:48");
  assert.equal(formatDateTime("2026-10-30T23:30:00", "Asia/Ho_Chi_Minh"), "31/10/2026 06:30");
  assert.equal(formatDateTime("không phải ngày"), "không phải ngày");
});

test("thời điểm áp dụng luật: ngày nêu trong câu hỏi, không nêu thì hiện hành, không biết thì không hiện", () => {
  assert.equal(appliedLaw("2019-06-01"), "Áp dụng quy định tại ngày 01/06/2019");
  assert.equal(appliedLaw(null), "Áp dụng quy định hiện hành");
  // Lượt mở lại từ lịch sử không có bước intake: không đoán
  assert.equal(appliedLaw(undefined), null);
});

test("thời điểm áp dụng theo độ chính xác backend trả: chỉ năm thì không bịa ngày 01/01", () => {
  assert.equal(appliedLaw("2019-01-01", "year"), "Áp dụng quy định năm 2019");
  assert.equal(appliedLaw("2019-06-01", "month"), "Áp dụng quy định tháng 06/2019");
  assert.equal(appliedLaw("2019-06-15", "day"), "Áp dụng quy định tại ngày 15/06/2019");
  assert.equal(appliedLaw(null, null), "Áp dụng quy định hiện hành");
});

test("số trong phép tính viết theo kiểu Việt Nam", () => {
  assert.equal(formatNumber(5000000), "5.000.000");
  assert.equal(formatNumber(1.5), "1,5");
});

test("bảng căn cứ: đã kiểm trước, chưa kiểm sau, giữ vị trí gốc để khớp số [n]", () => {
  const a = { ...base, passage_id: "a", verified: false };
  const b = { ...base, passage_id: "b", verified: true };
  const c = { ...base, passage_id: "c", verified: false };
  const d = { ...base, passage_id: "d", verified: true };
  assert.deepEqual(
    verifiedFirst([a, b, c, d]).map(({ c: x, i }) => [x.passage_id, i]),
    [
      ["b", 1],
      ["d", 3],
      ["a", 0],
      ["c", 2],
    ],
  );
});

test("hiệu lực của Khoản: phần bị tác động, nhãn, ngày; câu dài bị cắt; dữ liệu suy ra ghi rõ", () => {
  const e = {
    provision_text: "Khoản 2, Điều 98",
    effect: "expired_total",
    event_date: "2025-07-01",
    source_doc_id: "1",
    source_doc_num: "12/2025/NĐ-CP",
    source_in_corpus: true,
    source: "history",
  };
  assert.equal(validityEventText(e), "Khoản 2, Điều 98: Hết hiệu lực toàn bộ từ 01/07/2025");
  assert.equal(isInferredEvent(e), false);
  assert.equal(validityEventText({ ...e, provision_text: null, event_date: null }), "Hết hiệu lực toàn bộ");
  const long = validityEventText({ ...e, provision_text: "x".repeat(300) });
  assert.ok(long.startsWith(`${"x".repeat(160)}…: `));
  assert.equal(isInferredEvent({ ...e, source: "amending_text" }), true);
});


test("nhãn kết quả trong admin: refused ghi rõ từ chối, lượt lỗi là Lỗi", () => {
  assert.equal(adminOutcomeLabel("refused"), "Từ chối (ngoài phạm vi)");
  assert.equal(adminOutcomeLabel(null), "Lỗi");
  assert.equal(ADMIN_OUTCOME_LABELS.answered, "Đã trả lời");
  assert.equal(reasonLabel("out_of_scope"), "Ngoài phạm vi");
});
