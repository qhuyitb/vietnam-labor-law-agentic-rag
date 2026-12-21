// Kiểu dữ liệu khớp schema của backend FastAPI (src/lawrag/api: schemas.py, auth.py,
// conversations.py, admin.py, admin_users.py, admin_documents.py, events.py).

export type Outcome = "answered" | "clarify" | "refused" | "no_basis";

export type EscalationReason = "missing_document" | "retrieval_miss" | "out_of_scope";

export type Role = "user" | "admin";

export interface Citation {
  passage_id: string;
  doc_id: string;
  citation: string;
  doc_num: string | null;
  article_number: string | null;
  clause_number: string | null;
  quote: string;
  source_url: string | null;
  verified: boolean;
  // Hiệu lực của đoạn được trích; thiếu khi backend không tìm thấy đoạn trong ngữ cảnh
  validity?: string | null;
  eff_effect?: string | null;
  article_eff_effect?: string | null;
  superseded?: boolean;
}

// Văn bản liên quan trong kho khi outcome="no_basis"; câu trả lời lưu trước review #129 chỉ có
// số hiệu hoặc tên (`doc_id` null), khi đó không dẫn link
export interface RelatedDoc {
  doc_id: string | null;
  doc_num: string | null;
  title: string | null;
}

// Văn bản có trên vbpl.vn nhưng kho chưa nạp (tool check_source)
export interface MissingDoc {
  ref: string;
  doc_num: string | null;
  title: string | null;
  url: string;
}

// Một phép tính của tool calculate: công thức trích từ Điều luật, đầu vào, kết quả
export interface Calculation {
  expression: string;
  inputs: Record<string, number>;
  result: string;
  doc_id: string;
  passage_id: string;
  citation: string | null;
}

export type AsOfPrecision = "day" | "month" | "year";

export interface Answer {
  session_id: string;
  outcome: Outcome | null;
  refuse_kind?: "out_of_scope" | "chitchat" | null;
  awaiting_reply: boolean;
  final_answer: string | null;
  clarify_question: string | null;
  citations: Citation[];
  warnings: string[];
  related_docs: RelatedDoc[];
  // Các trường dưới thiếu ở câu trả lời từ backend cũ
  missing_docs?: MissingDoc[];
  // Thời điểm áp dụng luật; null: áp dụng quy định hiện hành (hoặc câu trả lời lưu trước khi có trường)
  as_of?: string | null;
  as_of_precision?: AsOfPrecision | null;
  calculations?: Calculation[];
  latency_ms: number;
  // Id để đánh giá câu trả lời; null khi đang chờ bổ sung hoặc backend không ghi được nhật ký
  answer_id?: number | null;
}

export interface ApiError {
  status: number;
  detail: string;
  retry_after_s: number | null;
  // Mã máy đọc của backend khi cần tách lỗi cùng status, ví dụ "guest_quota" (khách hết lượt, #159)
  code?: string;
}

export interface ToolCall {
  name: string;
  args: Record<string, unknown>;
  passages: number;
  cached: boolean;
}

export interface TopPassage {
  passage_id: string;
  citation: string;
  score: number | null;
}

// Sự kiện `step` của /stream: `node` cho biết các trường còn lại (src/lawrag/api/events.py)
export type StepEvent =
  | {
      node: "intake";
      route_label: string | null;
      standalone_question: string | null;
      sub_questions: string[];
      as_of: string | null;
    }
  | { node: "agent_retrieve"; tools: ToolCall[]; tool_call_count: number | null }
  | { node: "filter_validity"; kept: number }
  | { node: "rerank"; top: TopPassage[] }
  | {
      node: "grade_context";
      retrieval_eval: string | null;
      grade_skipped: boolean | null;
      feedback: string | null;
    }
  | { node: "expand_or_rewrite"; missing_kind: string | null; retrieval_tasks: string[] }
  | { node: "ask_user"; clarifications: number | null }
  | { node: "generate"; has_basis: boolean | null; citations: number }
  | { node: "verify_citations"; verified: number; rejected: number }
  | { node: "self_critique"; grounded?: string; complete?: boolean }
  | { node: "finalize"; outcome: Outcome | null };

// --- tài khoản (auth.py) ---

export interface User {
  id: number;
  email: string;
  display_name: string;
  created_at: string;
  role: Role;
  // false: vừa đăng ký, chưa bấm link xác minh trong mail (chưa có phiên đăng nhập)
  email_verified: boolean;
}

// --- hội thoại (conversations.py) ---

export interface ConversationSummary {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Message {
  id: number;
  role: "user" | "assistant";
  content: string;
  answer: Answer | null;
  feedback?: AnswerFeedback | null;
  created_at: string;
}

// --- đánh giá và góp ý (feedback.py) ---

export type Rating = "up" | "down";

export type FeedbackReason =
  | "wrong_info"
  | "wrong_citation"
  | "outdated"
  | "incomplete"
  | "unclear"
  | "other";

export type SiteFeedbackKind = "bug" | "feature" | "missing_document" | "other";

export interface AnswerFeedback {
  answer_id: number;
  rating: Rating;
  reasons: FeedbackReason[];
  comment: string | null;
  updated_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: Message[];
}

// --- quản trị ---

export interface Escalation {
  id: number;
  created_at: string;
  reason: string;
  resolved: boolean;
  question: string;
  missing_doc_ref: string | null;
  query_log_id: number | null;
  retrieved_context: Record<string, unknown>[];
  tool_trace: Record<string, unknown>[];
  // Số lần câu hỏi này (cùng lý do) thất bại khi còn chưa xử lý, và lần gần nhất
  occurrences: number;
  last_seen_at: string | null;
  resolved_at: string | null;
  resolution_note: string | null;
}

export interface CorpusStatus {
  snapshot_date: string | null;
  documents: number;
  articles: number;
  clauses: number;
  chunks: number | null;
  validity_conflicts: number;
  disabled_documents: number;
  last_loaded_at: string | null;
  index_status: string | null;
  index_id: string | null;
  llm_provider_kind: string;
  collection: string;
  open_escalations: number;
  warnings: string[];
}

// GET /ready (api/health.py): dịch vụ nào đang sống
export interface ReadyCheck {
  ok: boolean;
  required: boolean;
  latency_ms: number | null;
  detail: string | null;
}

export interface Ready {
  // ok: mọi dịch vụ sống; degraded: chỉ dịch vụ không bắt buộc (Redis) lỗi; down: thiếu dịch vụ bắt buộc
  status: "ok" | "degraded" | "down";
  checks: Record<string, ReadyCheck>;
}

export type EscalationSort = "last_seen" | "occurrences" | "created";

export interface AdminUser {
  id: number;
  email: string;
  display_name: string;
  role: Role;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
  locked_at: string | null;
  lock_reason: string | null;
  conversations: number;
}

export interface LegalDocument {
  doc_id: string;
  doc_num: string | null;
  title: string;
  doc_type: string | null;
  issue_date: string | null;
  eff_effect: string | null;
  eff_status_name: string | null;
  validity_conflict: boolean;
  source_url: string | null;
  disabled: boolean;
  disabled_at: string | null;
  disabled_reason: string | null;
}

export interface Relation {
  direction: "in" | "out";
  label: string;
  group: string;
  other_doc_id: string;
  other_doc_num: string | null;
  other_title: string | null;
  in_corpus: boolean;
}

export interface LegalDocumentDetail extends LegalDocument {
  agency_name: string | null;
  eff_status_code: string | null;
  eff_from: string | null;
  eff_to: string | null;
  eff_to_inferred: string | null;
  validity_conflict_note: string | null;
  validity_hint: string | null;
  superseded_by_doc_id: string | null;
  replaced_directly_by_doc_id: string | null;
  is_consolidated: boolean;
  articles: number;
  clauses: number;
  relations: Relation[];
  relation_total: number;
  updated_at: string | null;
}

// --- cổng thông tin (public.py) ---

export interface PublicStats {
  snapshot_date: string | null;
  documents: number;
  in_force_documents: number;
  articles: number;
  clauses: number;
  last_loaded_at: string | null;
}

export interface PublicDocument {
  doc_id: string;
  doc_num: string | null;
  title: string;
  doc_type: string | null;
  issue_date: string | null;
  eff_effect: string | null;
  eff_status_name: string | null;
  source_url: string | null;
}

export interface ArticleSummary {
  article_id: string;
  number: string | null;
  title: string | null;
  chapter_title: string | null;
  eff_effect: string | null;
}

export interface PublicDocumentDetail extends PublicDocument {
  agency_name: string | null;
  eff_from: string | null;
  eff_to: string | null;
  articles: ArticleSummary[];
  relations: Relation[];
  relation_total: number;
}

// Một sự kiện hiệu lực của Điều hoặc một Khoản của nó (bảng article_status). `eff_effect` của Điều
// chỉ có khi cả Điều bị tác động; Khoản hết hiệu lực thì chỉ có ở đây
export interface ArticleValidityEvent {
  provision_text: string | null;
  effect: string;
  event_date: string | null;
  source_doc_id: string | null;
  source_doc_num: string | null;
  source_in_corpus: boolean;
  // history: vbpl ghi; amending_text, amending_edge: suy từ văn bản sửa đổi
  source: string;
}

export interface PublicArticle extends ArticleSummary {
  doc_id: string;
  text: string;
  // Thiếu khi backend chưa có trường này
  validity_events?: ArticleValidityEvent[];
}

// --- quản trị góp ý (admin_feedback.py) ---

export type FeedbackStatus = "new" | "resolved";

export interface FeedbackStats {
  answers_total: number;
  answers_up: number;
  answers_down: number;
  answers_new: number;
  down_reasons: Record<string, number>;
  site_total: number;
  site_new: number;
  site_kinds: Record<string, number>;
}

export interface AnswerFeedbackItem {
  id: number;
  answer_id: number;
  rating: Rating;
  reasons: FeedbackReason[];
  comment: string | null;
  status: FeedbackStatus;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  user_email: string | null;
  question: string;
  outcome: string;
  answer: Answer | null;
}

export interface SiteFeedbackItem {
  id: number;
  kind: SiteFeedbackKind;
  content: string;
  email: string | null;
  from_account: boolean;
  status: FeedbackStatus;
  created_at: string;
  resolved_at: string | null;
}

// --- nhật ký thao tác quản trị (audit.py) ---

export interface AdminAction {
  id: number;
  created_at: string;
  // null: lệnh chạy trên máy
  admin_email: string | null;
  action: string;
  target_type: "user" | "document" | "escalation";
  target_id: string;
  target_label: string | null;
  detail: string | null;
}

// --- thống kê và câu hỏi quản trị (api/admin_stats.py, api/admin_queries.py) ---

export interface PeriodTotals {
  questions: number;
  answered: number;
  clarify: number;
  refused: number;
  no_basis: number;
  error: number;
  up: number;
  down: number;
  // Phân vị nearest-rank của latency_ms; null khi không có câu nào
  p50_ms: number | null;
  p95_ms: number | null;
}

export interface DayStat extends PeriodTotals {
  // Ngày giờ Việt Nam, YYYY-MM-DD
  day: string;
}

export interface AdminStats {
  days: 7 | 30;
  current: PeriodTotals;
  previous: PeriodTotals;
  by_day: DayStat[];
}

export interface AdminCounts {
  unanswered_open: number;
  unanswered_by_reason: Record<string, number>;
  feedback_new_down: number;
  site_feedback_new: number;
}

export interface QueryRow {
  id: number;
  created_at: string;
  question: string;
  outcome: Outcome | null;
  error: string | null;
  latency_ms: number;
  citation_count: number;
  rating: "up" | "down" | null;
  // "Khách" hoặc "Tài khoản #<id>", không lộ email
  asker: string;
}

export interface QueryPage {
  items: QueryRow[];
  total: number;
  page: number;
  page_size: number;
}

export interface FeedbackBrief {
  rating: string;
  reasons: string[];
  comment: string | null;
  created_at: string;
  status: string;
}

export interface QueryDetail extends QueryRow {
  standalone_question: string | null;
  route_label: string | null;
  iterations: number;
  tool_calls: number;
  llm_calls: number;
  prompt_tokens: number;
  completion_tokens: number;
  // JSON `Answer` đã trả; null nếu trống
  answer: Record<string, unknown> | null;
  // true khi `answer` có nhưng không đọc được
  answer_unreadable: boolean;
  clarify_question: string | null;
  reply: string | null;
  feedback: FeedbackBrief | null;
  escalation_id: number | null;
  escalation_reason: string | null;
}
