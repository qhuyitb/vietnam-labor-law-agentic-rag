// Nhãn tiếng Việt và mức màu cho các mã backend trả về.

import { formatDate } from "./format.ts";
import type { ArticleValidityEvent, Citation, EscalationReason, Outcome } from "./types.ts";

export const OUTCOME_LABELS: Record<Outcome, string> = {
  answered: "Đã trả lời",
  clarify: "Cần thêm thông tin",
  refused: "Ngoài phạm vi",
  no_basis: "Chưa đủ căn cứ",
};

export const REASON_LABELS: Record<EscalationReason, string> = {
  missing_document: "Thiếu văn bản trong kho",
  retrieval_miss: "Truy xuất trượt",
  out_of_scope: "Ngoài phạm vi",
};

export function reasonLabel(reason: string): string {
  return REASON_LABELS[reason as EscalationReason] ?? reason;
}

export const TOOL_LABELS: Record<string, string> = {
  search_legal: "Tìm theo nội dung",
  keyword_search: "Tìm theo từ khóa",
  get_document: "Mở văn bản",
  get_document_status: "Tra hiệu lực văn bản",
  get_related_documents: "Tra văn bản liên quan",
  lookup_definition: "Tra định nghĩa",
  check_source: "Kiểm tra trên vbpl.vn",
  calculate: "Tính toán",
};

export type Tone = "ok" | "warn" | "bad" | "unknown";

// Màu của nhãn hiệu lực. Hiệu lực riêng của Điều ưu tiên hơn của văn bản; "expired_partial" cấp
// văn bản nghĩa là văn bản hết hiệu lực một phần nhưng Điều này vẫn áp dụng.
export function validityTone(c: Citation): Tone {
  if (c.superseded) return "bad";
  switch (c.article_eff_effect) {
    case "expired_total":
    case "suspended":
      return "bad";
    case "expired_partial":
      return "warn";
  }
  switch (c.eff_effect) {
    case "in_force":
    case "expired_partial":
      return "ok";
    case "not_yet_in_force":
    case "suspended_partial":
      return "warn";
    case "expired_total":
    case "suspended":
    case "obsolete":
      return "bad";
    default:
      return "unknown";
  }
}

// Hiệu lực cấp văn bản (mã `eff_effect` của backend, vbpl/vocab.py)
export const EFFECT_LABELS: Record<string, string> = {
  in_force: "Còn hiệu lực",
  expired_partial: "Hết hiệu lực một phần",
  expired_total: "Hết hiệu lực toàn bộ",
  not_yet_in_force: "Chưa có hiệu lực",
  suspended: "Ngưng hiệu lực",
  suspended_partial: "Ngưng hiệu lực một phần",
  obsolete: "Không còn phù hợp",
};

export function effectLabel(effect: string | null): string {
  return effect ? (EFFECT_LABELS[effect] ?? effect) : "Chưa rõ";
}

// Màu nhãn hiệu lực của một văn bản (không xét riêng Điều)
export function effectTone(effect: string | null): Tone {
  return validityTone({ eff_effect: effect } as Citation);
}

// Phần bị tác động có khi là cả một câu dài của văn bản sửa đổi: cắt cho gọn
const PART_MAX = 160;

// Một dòng hiệu lực trong Điều: "Khoản 2, Điều 98: Hết hiệu lực toàn bộ từ 01/07/2025". Văn bản tác
// động hiện riêng (có link). Dữ liệu suy từ văn bản sửa đổi được ghi rõ là suy ra.
export function validityEventText(e: ArticleValidityEvent): string {
  const raw = (e.provision_text ?? "").trim();
  const part = raw.length > PART_MAX ? `${raw.slice(0, PART_MAX).trimEnd()}…` : raw;
  const when = e.event_date ? ` từ ${formatDate(e.event_date)}` : "";
  const what = `${effectLabel(e.effect)}${when}`;
  return part ? `${part}: ${what}` : what;
}

export function isInferredEvent(e: ArticleValidityEvent): boolean {
  return e.source !== "history";
}

export const ROLE_LABELS: Record<string, string> = { user: "Người dùng", admin: "Quản trị viên" };

export function roleLabel(role: string): string {
  return ROLE_LABELS[role] ?? role;
}

// Chiều quan hệ văn bản, nhìn từ văn bản đang xem
export function relationDirection(direction: "in" | "out"): string {
  return direction === "out" ? "Văn bản này tác động lên" : "Bị tác động bởi";
}

// "Điều 98, Khoản 1" từ số Điều/Khoản; rỗng khi trích dẫn không có vị trí
export function provision(c: Citation): string {
  const parts = [];
  if (c.article_number) parts.push(`Điều ${c.article_number}`);
  if (c.clause_number) parts.push(`Khoản ${c.clause_number}`);
  return parts.join(", ");
}

// Lý do đánh giá "chưa tốt" (feedback.py)
export const FEEDBACK_REASON_LABELS: Record<string, string> = {
  wrong_info: "Thông tin sai",
  wrong_citation: "Trích dẫn không đúng hoặc không liên quan",
  outdated: "Văn bản đã hết hiệu lực",
  incomplete: "Thiếu ý",
  unclear: "Khó hiểu",
  other: "Khác",
};

export const SITE_FEEDBACK_KIND_LABELS: Record<string, string> = {
  bug: "Báo lỗi",
  feature: "Đề xuất tính năng",
  missing_document: "Thiếu văn bản",
  other: "Khác",
};

export const labelOf = (labels: Record<string, string>, code: string) => labels[code] ?? code;

// Thao tác trong nhật ký quản trị (audit.py, manage.py)
export const ADMIN_ACTION_LABELS: Record<string, string> = {
  "user.lock": "Khóa tài khoản",
  "user.unlock": "Mở khóa tài khoản",
  "user.grant_admin": "Cấp quyền quản trị",
  "user.revoke_admin": "Thu hồi quyền quản trị",
  "user.reset_password": "Đặt lại mật khẩu",
  "document.disable": "Ngừng dùng văn bản",
  "document.enable": "Dùng lại văn bản",
  "escalation.resolve": "Xử lý câu leo thang",
  "escalation.reopen": "Mở lại câu leo thang",
};

export const TARGET_TYPE_LABELS: Record<string, string> = {
  user: "Tài khoản",
  document: "Văn bản",
  escalation: "Hàng đợi leo thang",
};

// Lý do khóa tài khoản, ngừng dùng văn bản: backend nhận tối đa 500 ký tự
export const MAX_REASON_CHARS = 500;

// Thứ tự thẻ trong bảng Căn cứ pháp lý: trích dẫn đã kiểm trước, chưa kiểm sau, giữ thứ tự gốc trong
// mỗi nhóm. `i` là vị trí gốc, khớp số [i + 1] trong câu trả lời.
export function verifiedFirst(citations: readonly Citation[]): { c: Citation; i: number }[] {
  const all = citations.map((c, i) => ({ c, i }));
  return [...all.filter((x) => x.c.verified), ...all.filter((x) => !x.c.verified)];
}

// --- trang quản trị ---

// Mục trên sidebar quản trị, theo thứ tự hiện
export const ADMIN_SECTIONS = [
  { href: "/admin", label: "Tổng quan" },
  { href: "/admin/questions", label: "Câu hỏi" },
  { href: "/admin/unanswered", label: "Câu chưa trả lời được" },
  { href: "/admin/feedback", label: "Đánh giá & góp ý" },
  { href: "/admin/documents", label: "Văn bản" },
  { href: "/admin/users", label: "Người dùng" },
  { href: "/admin/audit", label: "Nhật ký" },
  { href: "/admin/system", label: "Hệ thống" },
] as const;

export type AdminSectionHref = (typeof ADMIN_SECTIONS)[number]["href"];

// Lượt chạy lỗi (query_logs có error, không có outcome)
export const ERROR_LABEL = "Lỗi";

// Kết quả của một lượt hỏi trong admin: thêm "error" cho lượt lỗi
export type OutcomeKey = Outcome | "error";

export const OUTCOME_KEYS: readonly OutcomeKey[] = [
  "answered",
  "clarify",
  "refused",
  "no_basis",
  "error",
];

// Trong admin, `refused` ghi rõ là Agent từ chối; lý do leo thang `out_of_scope` vẫn là "Ngoài phạm vi"
export const ADMIN_OUTCOME_LABELS: Record<OutcomeKey, string> = {
  ...OUTCOME_LABELS,
  refused: "Từ chối (ngoài phạm vi)",
  error: ERROR_LABEL,
};

// Nhãn kết quả của một dòng query_logs: không có outcome là lượt lỗi
export function adminOutcomeLabel(outcome: Outcome | null): string {
  return ADMIN_OUTCOME_LABELS[outcome ?? "error"];
}

// Màu chuỗi trên biểu đồ: biến CSS khai báo ở app/(admin)/admin/admin.css (có bản tối)
export const OUTCOME_COLORS: Record<OutcomeKey, string> = {
  answered: "var(--adm-c-answered)",
  clarify: "var(--adm-c-clarify)",
  refused: "var(--adm-c-refused)",
  no_basis: "var(--adm-c-no-basis)",
  error: "var(--adm-c-error)",
};

export const OUTCOME_TONES: Record<OutcomeKey, Tone> = {
  answered: "ok",
  clarify: "unknown",
  refused: "unknown",
  no_basis: "warn",
  error: "bad",
};

export const RATING_COLORS = { up: "var(--adm-c-up)", down: "var(--adm-c-down)" } as const;

export const RATING_LABELS = { up: "Hữu ích", down: "Chưa tốt" } as const;

// Màu nhãn lý do câu chưa trả lời được; ngoài phạm vi là trung tính vì không cần xử lý
export const REASON_TONES: Record<EscalationReason, Tone> = {
  missing_document: "warn",
  retrieval_miss: "bad",
  out_of_scope: "unknown",
};

export const REASON_COLORS: Record<EscalationReason, string> = {
  missing_document: "var(--adm-c-no-basis)",
  retrieval_miss: "var(--adm-c-error)",
  out_of_scope: "var(--adm-c-refused)",
};
