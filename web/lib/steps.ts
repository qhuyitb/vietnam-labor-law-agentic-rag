// Diễn giải sự kiện `step` của /stream thành câu cho người dùng đọc: Agent đang tìm gì, chấm ngữ
// cảnh ra sao, đang sinh câu trả lời.

import { formatDate } from "./format.ts";
import { OUTCOME_LABELS, TOOL_LABELS } from "./labels.ts";
import type { StepEvent, ToolCall } from "./types.ts";

export interface StepView {
  title: string;
  details: string[];
}

const GRADE_LABELS: Record<string, string> = {
  correct: "đủ để trả lời",
  ambiguous: "còn mơ hồ",
  incorrect: "chưa dùng được",
};

const MISSING_LABELS: Record<string, string> = {
  cross_reference: "lần theo điều luật được dẫn chiếu",
  phrasing: "diễn đạt lại truy vấn",
  scope: "đổi cách tìm, mở rộng phạm vi",
};

const GROUNDED_LABELS: Record<string, string> = {
  full: "bám đủ căn cứ",
  partial: "bám một phần căn cứ",
  none: "không bám căn cứ",
};

// Tham số đáng hiện của một lượt gọi tool: truy vấn, số hiệu, thuật ngữ...
function toolArgs(args: Record<string, unknown>): string {
  const values = Object.values(args)
    .filter((v) => typeof v === "string" || typeof v === "number")
    .map(String);
  return values.length ? `“${values.join(" · ")}”` : "";
}

function toolLine(t: ToolCall): string {
  const name = TOOL_LABELS[t.name] ?? t.name;
  const args = toolArgs(t.args);
  const result = t.cached ? "dùng lại kết quả trước" : `${t.passages} đoạn`;
  return [name, args, `→ ${result}`].filter(Boolean).join(" ");
}

export function describeStep(step: StepEvent): StepView {
  switch (step.node) {
    case "intake": {
      if (step.route_label === "refuse") return { title: "Câu hỏi nằm ngoài phạm vi", details: [] };
      if (step.route_label === "clarify") return { title: "Câu hỏi cần thêm thông tin", details: [] };
      const details = [];
      if (step.standalone_question) details.push(`Câu hỏi: ${step.standalone_question}`);
      for (const q of step.sub_questions ?? []) details.push(`Câu con: ${q}`);
      if (step.as_of) details.push(`Thời điểm áp dụng: ${formatDate(step.as_of)}`);
      return { title: "Phân tích câu hỏi", details };
    }
    case "agent_retrieve":
      return {
        title: step.tools.length ? "Tra cứu văn bản" : "Tra cứu văn bản (không gọi thêm công cụ)",
        details: step.tools.map(toolLine),
      };
    case "filter_validity":
      return { title: `Lọc hiệu lực: giữ ${step.kept} đoạn`, details: [] };
    case "rerank":
      return {
        title: "Xếp hạng lại các đoạn tìm được",
        details: step.top
          .slice(0, 3)
          .map((p) => (p.score === null ? p.citation : `${p.citation} (${p.score.toFixed(2)})`)),
      };
    case "grade_context": {
      const verdict = GRADE_LABELS[step.retrieval_eval ?? ""] ?? step.retrieval_eval ?? "";
      const how = step.grade_skipped ? " (theo điểm xếp hạng)" : "";
      return {
        title: `Đánh giá ngữ cảnh: ${verdict}${how}`,
        details: step.feedback ? [step.feedback] : [],
      };
    }
    case "expand_or_rewrite":
      return {
        title: `Tìm thêm: ${MISSING_LABELS[step.missing_kind ?? ""] ?? "tìm lại"}`,
        details: step.retrieval_tasks,
      };
    case "ask_user":
      return { title: "Đã nhận thông tin bổ sung, tìm tiếp", details: [] };
    case "generate":
      return {
        title:
          step.has_basis === false
            ? "Sinh câu trả lời: mô hình báo chưa đủ căn cứ"
            : `Sinh câu trả lời (${step.citations} trích dẫn)`,
        details: [],
      };
    case "verify_citations":
      return {
        title: `Kiểm tra trích dẫn: ${step.verified} đạt, ${step.rejected} bị loại`,
        details: [],
      };
    case "self_critique": {
      const grounded = GROUNDED_LABELS[step.grounded ?? ""] ?? "";
      const complete = step.complete === false ? ", còn thiếu ý" : "";
      return { title: `Tự đánh giá: ${grounded}${complete}`, details: [] };
    }
    case "finalize":
      return {
        title: `Hoàn tất: ${step.outcome ? OUTCOME_LABELS[step.outcome] : "không rõ kết quả"}`,
        details: [],
      };
  }
}
