// Gọi backend qua route proxy cùng origin (`/api/...`, app/api/[...path]/route.ts): trình duyệt
// không cần biết URL của FastAPI, demo chỉ mở một Cloudflare Tunnel cho giao diện. Cookie phiên
// đăng nhập (httpOnly) do trình duyệt tự gửi kèm vì cùng origin; mã JavaScript không đọc được nó.

import { SseParser, type SseMessage } from "./sse.ts";
import type {
  AdminAction,
  AdminUser,
  Answer,
  AnswerFeedback,
  AnswerFeedbackItem,
  ApiError,
  ConversationDetail,
  ConversationSummary,
  CorpusStatus,
  AdminCounts,
  AdminStats,
  Escalation,
  EscalationSort,
  QueryDetail,
  QueryPage,
  FeedbackReason,
  FeedbackStats,
  FeedbackStatus,
  LegalDocument,
  LegalDocumentDetail,
  Page,
  PublicArticle,
  PublicDocument,
  PublicDocumentDetail,
  PublicStats,
  Rating,
  Ready,
  SiteFeedbackItem,
  SiteFeedbackKind,
  StepEvent,
  User,
} from "./types.ts";

export class ApiFailure extends Error {
  readonly error: ApiError;

  constructor(error: ApiError) {
    super(error.detail);
    this.error = error;
  }
}

// Câu lỗi tiếng Việt cho các lỗi kiểm tra đầu vào hay gặp (422 của FastAPI viết tiếng Anh)
function validationDetail(items: unknown[]): string {
  const first = items[0] as { loc?: unknown[]; type?: string; msg?: string } | undefined;
  const field = first?.loc?.[first.loc.length - 1];
  if (field === "email") return "Email không hợp lệ.";
  if (field === "password" || field === "new_password") {
    return first?.type === "string_too_short"
      ? "Mật khẩu phải có ít nhất 8 ký tự."
      : "Mật khẩu không hợp lệ.";
  }
  if (field === "display_name") return "Tên hiển thị tối đa 120 ký tự.";
  if (field === "token") return "Link không hợp lệ. Mở lại đúng link trong mail.";
  if (field === "question" || field === "reply") return "Nội dung không được để trống.";
  if (field === "reason") return "Lý do tối đa 500 ký tự.";
  if (field === "note") return "Ghi chú tối đa 1000 ký tự.";
  return "Dữ liệu gửi lên không hợp lệ.";
}

// Thân lỗi của backend là ErrorOut; 422 của FastAPI là danh sách lỗi kiểm tra đầu vào
export function errorFromBody(status: number, body: unknown, retryAfter: string | null): ApiError {
  const retry = retryAfter && /^\d+$/.test(retryAfter) ? Number(retryAfter) : null;
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") {
      const r = (body as { retry_after_s?: unknown }).retry_after_s;
      const code = (body as { code?: unknown }).code;
      return {
        status,
        detail,
        retry_after_s: typeof r === "number" ? r : retry,
        ...(typeof code === "string" ? { code } : {}),
      };
    }
    if (status === 422 && Array.isArray(detail)) {
      return { status, detail: validationDetail(detail), retry_after_s: null };
    }
  }
  return { status, detail: `Lỗi HTTP ${status}.`, retry_after_s: retry };
}

async function failure(res: Response): Promise<ApiFailure> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    // thân không phải JSON (proxy trung gian trả HTML chẳng hạn)
  }
  return new ApiFailure(errorFromBody(res.status, body, res.headers.get("retry-after")));
}

// Dài hơn thời gian chờ của proxy (30 giây) để proxy kịp trả câu 504 rõ ràng
const REQUEST_TIMEOUT_MS = 35_000;

// Phát khi một API cần đăng nhập trả 401: phiên hết hạn, bị đăng xuất ở thiết bị khác (đổi mật khẩu)
// hay tài khoản bị khóa. AuthProvider nghe để chuyển giao diện về trạng thái khách.
export const SESSION_LOST_EVENT = "lawrag:session-lost";

// 401 của các API này là kết quả bình thường (sai mật khẩu, chưa đăng nhập), không phải mất phiên
export function signalsLostSession(path: string, status: number): boolean {
  return status === 401 && !path.startsWith("auth/");
}

// Gửi một request JSON; 204 trả `undefined`
async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api/${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  if (signalsLostSession(path, res.status) && typeof window !== "undefined") {
    window.dispatchEvent(new Event(SESSION_LOST_EVENT));
  }
  if (!res.ok) throw await failure(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export function query(params: Record<string, string | number | boolean | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") q.set(key, String(value));
  }
  const text = q.toString();
  return text ? `?${text}` : "";
}

// --- hỏi đáp ---

// Xử lý một sự kiện SSE: `step` gọi `onStep`, `result` trả Answer, `error` ném ApiFailure
export function handleMessage(m: SseMessage, onStep: (s: StepEvent) => void): Answer | null {
  if (m.event === "step") {
    onStep(JSON.parse(m.data) as StepEvent);
    return null;
  }
  if (m.event === "result") return JSON.parse(m.data) as Answer;
  if (m.event === "error") throw new ApiFailure(JSON.parse(m.data) as ApiError);
  return null;
}

// Thông tin đi kèm một lượt hỏi, đọc từ header của response
export interface StreamMeta {
  // Số câu khách còn hỏi được trong cửa sổ hạn mức (#159); null khi là tài khoản hoặc không đếm
  guestQuotaRemaining: number | null;
}

export function streamMeta(headers: Headers): StreamMeta {
  const raw = headers.get("x-guest-quota-remaining");
  return { guestQuotaRemaining: raw !== null && /^\d{1,6}$/.test(raw) ? Number(raw) : null };
}

// Gửi một request SSE (/stream hoặc /resume/stream), gọi `onStep` theo từng bước, trả Answer cuối
async function streamAnswer(
  path: string,
  body: unknown,
  onStep: (s: StepEvent) => void,
  signal?: AbortSignal,
  onMeta?: (meta: StreamMeta) => void,
): Promise<Answer> {
  const res = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw await failure(res);
  onMeta?.(streamMeta(res.headers));
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  const parser = new SseParser();
  let answer: Answer | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    const messages = done ? parser.flush() : parser.push(value);
    for (const m of messages) answer = handleMessage(m, onStep) ?? answer;
    if (done) break;
  }
  if (!answer) {
    throw new ApiFailure({
      status: 502,
      detail: "Kết nối bị ngắt trước khi có kết quả.",
      retry_after_s: null,
    });
  }
  return answer;
}

export function streamQuestion(
  question: string,
  sessionId: string | null,
  onStep: (s: StepEvent) => void,
  signal?: AbortSignal,
  onMeta?: (meta: StreamMeta) => void,
): Promise<Answer> {
  const body = sessionId ? { question, session_id: sessionId } : { question };
  return streamAnswer("stream", body, onStep, signal, onMeta);
}

// Trả lời câu hệ thống hỏi lại: graph chạy lại cả vòng truy xuất nên cũng phát từng bước như khi hỏi
// (review #133 W12); ping SSE giữ kết nối qua Cloudflare Tunnel khi chạy lâu
export function resumeStream(
  sessionId: string,
  reply: string,
  onStep: (s: StepEvent) => void,
  signal?: AbortSignal,
): Promise<Answer> {
  return streamAnswer("resume/stream", { session_id: sessionId, reply }, onStep, signal);
}

// --- tài khoản ---

// Người đang đăng nhập; chưa đăng nhập (401) thì null
export async function getMe(): Promise<User | null> {
  try {
    return await request<User>("GET", "auth/me");
  } catch (e) {
    if (e instanceof ApiFailure && e.error.status === 401) return null;
    throw e;
  }
}

export const login = (email: string, password: string) =>
  request<User>("POST", "auth/login", { email, password });

export const register = (email: string, password: string, displayName: string) =>
  request<User>("POST", "auth/register", { email, password, display_name: displayName });

export const logout = () => request<void>("POST", "auth/logout");

// Xác minh email và đặt lại mật khẩu bằng link một lần trong mail (token lấy từ `?token=` của trang)
export const verifyEmail = (token: string) =>
  request<User>("POST", "auth/verify-email", { token });

// Gửi lại mail xác minh, quên mật khẩu: backend luôn trả 204 dù email có tài khoản hay không
export const resendVerification = (email: string) =>
  request<void>("POST", "auth/resend-verification", { email });

export const forgotPassword = (email: string) =>
  request<void>("POST", "auth/forgot-password", { email });

export const resetPassword = (token: string, newPassword: string) =>
  request<void>("POST", "auth/reset-password", { token, new_password: newPassword });

export const updateProfile = (displayName: string) =>
  request<User>("PATCH", "auth/me", { display_name: displayName });

// Tự xóa tài khoản (DELETE /auth/me): nhập lại mật khẩu; backend xóa hội thoại, phiên đăng nhập, tài
// khoản. Quản trị viên nhận 409 (phải thu hồi quyền admin trên máy chủ trước).
export const deleteAccount = (password: string) =>
  request<void>("DELETE", "auth/me", { password });

export const changePassword = (currentPassword: string, newPassword: string) =>
  request<void>("POST", "auth/change-password", {
    current_password: currentPassword,
    new_password: newPassword,
  });

// --- hội thoại ---

export const listConversations = (page = 1, pageSize = 50) =>
  request<Page<ConversationSummary>>("GET", `conversations${query({ page, page_size: pageSize })}`);

export const getConversation = (id: string) =>
  request<ConversationDetail>("GET", `conversations/${encodeURIComponent(id)}`);

export const renameConversation = (id: string, title: string) =>
  request<ConversationSummary>("PATCH", `conversations/${encodeURIComponent(id)}`, { title });

export const deleteConversation = (id: string) =>
  request<void>("DELETE", `conversations/${encodeURIComponent(id)}`);

// --- đánh giá và góp ý ---

export const rateAnswer = (
  answerId: number,
  sessionId: string,
  rating: Rating,
  reasons: FeedbackReason[] = [],
  comment = "",
) =>
  request<AnswerFeedback>("POST", "feedback/answers", {
    answer_id: answerId,
    session_id: sessionId,
    rating,
    reasons,
    comment: comment.trim() || null,
  });

export const unrateAnswer = (answerId: number, sessionId: string) =>
  request<void>("DELETE", `feedback/answers/${answerId}${query({ session_id: sessionId })}`);

export const sendSiteFeedback = (kind: SiteFeedbackKind, content: string, email: string) =>
  request<{ id: number }>("POST", "feedback/site", {
    kind,
    content,
    email: email.trim() || null,
  });

// --- cổng thông tin ---

export const getPublicStats = () => request<PublicStats>("GET", "public/stats");

export const getDocumentTypes = () => request<string[]>("GET", "public/document-types");

export interface PublicDocumentFilters {
  q?: string;
  doc_type?: string;
  eff_effect?: string;
  page?: number;
}

export const listPublicDocuments = (f: PublicDocumentFilters, pageSize = 10) =>
  request<Page<PublicDocument>>("GET", `public/documents${query({ ...f, page_size: pageSize })}`);

export const getPublicDocument = (docId: string) =>
  request<PublicDocumentDetail>("GET", `public/documents/${encodeURIComponent(docId)}`);

export const getArticle = (articleId: string) =>
  request<PublicArticle>("GET", `public/articles/${encodeURIComponent(articleId)}`);

// --- quản trị ---

export const getCorpusStatus = () => request<CorpusStatus>("GET", "admin/corpus-status");

// /ready trả 503 khi thiếu dịch vụ bắt buộc nhưng thân vẫn là trạng thái từng dịch vụ: đọc cả 200 lẫn 503
export async function getReady(): Promise<Ready> {
  const res = await fetch("/api/ready", { signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
  if (res.status !== 200 && res.status !== 503) throw await failure(res);
  return (await res.json()) as Ready;
}

export interface UserFilters {
  q?: string;
  status?: "all" | "active" | "locked";
  role?: string;
  page?: number;
}

export const listUsers = (f: UserFilters, pageSize = 20) =>
  request<Page<AdminUser>>(
    "GET",
    `admin/users${query({ q: f.q, status: f.status, role: f.role, page: f.page, page_size: pageSize })}`,
  );

export const lockUser = (id: number, reason: string) =>
  request<AdminUser>("POST", `admin/users/${id}/lock`, { reason: reason || null });

export const unlockUser = (id: number) => request<AdminUser>("POST", `admin/users/${id}/unlock`);

export interface DocumentFilters {
  q?: string;
  eff_effect?: string;
  disabled?: "" | "true" | "false";
  conflict?: boolean;
  page?: number;
}

export const listDocuments = (f: DocumentFilters, pageSize = 20) =>
  request<Page<LegalDocument>>(
    "GET",
    `admin/documents${query({
      q: f.q,
      eff_effect: f.eff_effect,
      disabled: f.disabled,
      conflict: f.conflict ? true : undefined,
      page: f.page,
      page_size: pageSize,
    })}`,
  );

export const getDocument = (docId: string) =>
  request<LegalDocumentDetail>("GET", `admin/documents/${encodeURIComponent(docId)}`);

export const disableDocument = (docId: string, reason: string) =>
  request<LegalDocument>("POST", `admin/documents/${encodeURIComponent(docId)}/disable`, {
    reason: reason || null,
  });

export const enableDocument = (docId: string) =>
  request<LegalDocument>("POST", `admin/documents/${encodeURIComponent(docId)}/enable`);

export interface EscalationFilters {
  reason?: string;
  // Bỏ trống: mọi trạng thái; false: chưa xử lý; true: đã xử lý
  resolved?: boolean;
  // true: chỉ nhóm xử lý được (không tính out_of_scope)
  actionable?: boolean;
  page?: number;
  // Bỏ trống: thứ tự mặc định của backend (gặp gần nhất trước)
  sort?: EscalationSort;
}

export function escalationsQuery(
  params: EscalationFilters & { pageSize?: number; csv?: boolean },
): string {
  const q = new URLSearchParams();
  if (params.reason) q.set("reason", params.reason);
  if (params.resolved !== undefined) q.set("resolved", String(params.resolved));
  if (params.actionable) q.set("actionable", "true");
  if (params.sort && params.sort !== "last_seen") q.set("sort", params.sort);
  if (params.csv) q.set("format", "csv");
  else {
    q.set("page", String(params.page ?? 1));
    q.set("page_size", String(params.pageSize ?? 20));
  }
  return q.toString();
}

export const listEscalations = (f: EscalationFilters, pageSize = 20) =>
  request<Page<Escalation>>("GET", `admin/escalations?${escalationsQuery({ ...f, pageSize })}`);

export const getEscalation = (id: number) => request<Escalation>("GET", `admin/escalations/${id}`);

// Đường tải CSV (cùng thứ tự với bảng): cookie phiên đi kèm vì cùng origin, nên chỉ cần một link
export const escalationsCsvUrl = (f: EscalationFilters) =>
  `/api/admin/escalations?${escalationsQuery({ ...f, csv: true })}`;

export const getAdminStats = (days: 7 | 30) =>
  request<AdminStats>("GET", `admin/stats${query({ days })}`);

export const getAdminCounts = () => request<AdminCounts>("GET", "admin/counts");

export interface QueryFilters {
  date_from?: string;
  date_to?: string;
  outcome?: string;
  rating?: "" | "up" | "down";
  q?: string;
  page?: number;
}

export const listQueries = (f: QueryFilters, pageSize = 20) =>
  request<QueryPage>(
    "GET",
    `admin/queries${query({
      date_from: f.date_from,
      date_to: f.date_to,
      outcome: f.outcome,
      rating: f.rating,
      q: f.q,
      page: f.page,
      page_size: pageSize,
    })}`,
  );

export const getQuery = (id: number) => request<QueryDetail>("GET", `admin/queries/${id}`);

export const resolveEscalation = (id: number, resolved: boolean, note = "") =>
  request<Escalation>("PATCH", `admin/escalations/${id}`, {
    resolved,
    note: note.trim() || null,
  });

export interface AdminActionFilters {
  target_type?: "" | "user" | "document" | "escalation";
  page?: number;
}

export const listAdminActions = (f: AdminActionFilters, pageSize = 20) =>
  request<Page<AdminAction>>("GET", `admin/actions${query({ ...f, page_size: pageSize })}`);

export const getFeedbackStats = () => request<FeedbackStats>("GET", "admin/feedback/stats");

export interface AnswerFeedbackFilters {
  rating?: Rating | "";
  reason?: FeedbackReason | "";
  status?: FeedbackStatus | "all";
  page?: number;
}

export const listAnswerFeedback = (f: AnswerFeedbackFilters, pageSize = 20) =>
  request<Page<AnswerFeedbackItem>>(
    "GET",
    `admin/feedback/answers${query({ ...f, page_size: pageSize })}`,
  );

export interface SiteFeedbackFilters {
  kind?: SiteFeedbackKind | "";
  status?: FeedbackStatus | "all";
  page?: number;
}

export const listSiteFeedback = (f: SiteFeedbackFilters, pageSize = 20) =>
  request<Page<SiteFeedbackItem>>("GET", `admin/feedback/site${query({ ...f, page_size: pageSize })}`);

export const setFeedbackStatus = (kind: "answers" | "site", id: number, status: FeedbackStatus) =>
  request<{ id: number; status: FeedbackStatus; resolved_at: string | null }>(
    "PATCH",
    `admin/feedback/${kind}/${id}`,
    { status },
  );

// Câu báo lỗi cho người dùng theo mã HTTP
export function errorMessage(e: unknown): string {
  if (e instanceof ApiFailure) {
    const { status, detail, retry_after_s, code } = e.error;
    // Khách hết hạn mức (#159): mời đăng nhập, không phải "thao tác quá nhanh". Backend đã viết sẵn câu
    // kèm số câu đang cấu hình
    if (status === 429 && code === "guest_quota") {
      return detail || "Bạn đã dùng hết câu hỏi miễn phí trong 24 giờ. Đăng nhập để hỏi tiếp.";
    }
    // Đăng ký lại ngay sau khi vừa gửi mail xác minh: câu của backend nói rõ lý do và số giây
    if (status === 429 && code === "mail_cooldown") return capitalize(detail);
    if (status === 429) {
      return `Bạn thao tác quá nhanh, vui lòng thử lại sau ${retry_after_s ?? "ít"} giây.`;
    }
    if (status === 503 || status === 504) {
      return `Hệ thống tạm thời chưa trả lời được: ${detail}. Vui lòng thử lại sau.`;
    }
    return capitalize(detail);
  }
  if (e instanceof DOMException && e.name === "TimeoutError") {
    return "Máy chủ không phản hồi, vui lòng thử lại sau ít phút.";
  }
  if (e instanceof DOMException && e.name === "AbortError") return "Đã hủy.";
  return "Không kết nối được tới máy chủ.";
}

function capitalize(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}
