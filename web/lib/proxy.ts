// Logic thuần của route proxy (app/api/[...path]/route.ts): endpoint nào được chuyển tiếp, URL
// đích, header nào đi qua. Chỉ chuyển tiếp các endpoint giao diện dùng, không mở cả backend
// (/docs, /openapi.json và mọi đường khác trả 404).

export type Method = "GET" | "POST" | "PATCH" | "DELETE";

// Một phần đường dẫn do người dùng điền (session_id, doc_id, id tài khoản)
const ID = "[A-Za-z0-9_.:-]{1,64}";

const ROUTES: readonly { pattern: RegExp; methods: readonly Method[] }[] = [
  { pattern: /^invoke$/, methods: ["POST"] },
  { pattern: /^stream$/, methods: ["POST"] },
  { pattern: /^resume$/, methods: ["POST"] },
  { pattern: /^resume\/stream$/, methods: ["POST"] },
  {
    pattern:
      /^auth\/(register|login|logout|change-password|verify-email|resend-verification|forgot-password|reset-password)$/,
    methods: ["POST"],
  },
  { pattern: /^auth\/me$/, methods: ["GET", "PATCH", "DELETE"] },
  { pattern: /^conversations$/, methods: ["GET"] },
  { pattern: new RegExp(`^conversations/${ID}$`), methods: ["GET", "PATCH", "DELETE"] },
  { pattern: /^admin\/(escalations|corpus-status|users|documents|actions)$/, methods: ["GET"] },
  { pattern: /^admin\/escalations\/\d{1,12}$/, methods: ["GET", "PATCH"] },
  { pattern: /^admin\/(stats|counts|queries)$/, methods: ["GET"] },
  { pattern: /^admin\/queries\/\d{1,12}$/, methods: ["GET"] },
  { pattern: /^admin\/users\/\d{1,12}\/(lock|unlock)$/, methods: ["POST"] },
  { pattern: new RegExp(`^admin/documents/${ID}$`), methods: ["GET"] },
  { pattern: new RegExp(`^admin/documents/${ID}/(disable|enable)$`), methods: ["POST"] },
  { pattern: /^admin\/feedback\/(stats|answers|site)$/, methods: ["GET"] },
  { pattern: /^admin\/feedback\/(answers|site)\/\d{1,12}$/, methods: ["PATCH"] },
  { pattern: /^feedback\/(answers|site)$/, methods: ["POST"] },
  { pattern: /^feedback\/answers\/\d{1,12}$/, methods: ["DELETE"] },
  { pattern: /^public\/(stats|documents|document-types)$/, methods: ["GET"] },
  // Dịch vụ nào đang sống (trang tổng quan quản trị); không cần đăng nhập, không lộ địa chỉ hay khóa
  { pattern: /^ready$/, methods: ["GET"] },
  { pattern: new RegExp(`^public/(documents|articles)/${ID}$`), methods: ["GET"] },
];

// Request nào có thân thì chuyển lên backend. POST và PATCH luôn có; DELETE chỉ khi trình duyệt gửi
// thân (DELETE /auth/me kèm mật khẩu), các DELETE khác không có thân nên không gửi thân rỗng.
export function forwardsBody(method: string, headers: Headers): boolean {
  if (method === "POST" || method === "PATCH") return true;
  return method === "DELETE" && headers.has("content-type");
}

// Mã (doc_id, session_id...) đúng định dạng của mẫu `ID`; "." và ".." bị loại vì đổi được đường dẫn
export function isValidId(id: string): boolean {
  return id !== "." && id !== ".." && new RegExp(`^${ID}$`).test(id);
}

export function isAllowed(path: readonly string[], method: string): boolean {
  // "." và ".." khớp mẫu ID nhưng sẽ đưa URL đích sang đường khác của backend
  if (path.some((segment) => segment === "." || segment === "..")) return false;
  const endpoint = path.join("/");
  return ROUTES.some((r) => r.pattern.test(endpoint) && r.methods.includes(method as Method));
}

// URL đích trên backend; null khi endpoint hoặc method không nằm trong danh sách cho phép
export function targetUrl(
  apiUrl: string,
  path: readonly string[],
  method: string,
  search: string,
): URL | null {
  if (!isAllowed(path, method)) return null;
  const base = apiUrl.endsWith("/") ? apiUrl : `${apiUrl}/`;
  const url = new URL(path.map(encodeURIComponent).join("/"), base);
  url.search = search;
  return url;
}

// Cookie mang phiên đăng nhập (httpOnly, backend đặt); IP người dùng do Cloudflare Tunnel gắn, để
// backend đếm rate limit theo người chứ không theo proxy
const REQUEST_HEADERS = ["content-type", "accept", "cookie", "cf-connecting-ip", "x-forwarded-for"];
// `x-guest-quota-remaining`: số câu khách còn hỏi được (#159), giao diện đọc để nhắc đăng nhập
const RESPONSE_HEADERS = [
  "content-type",
  "retry-after",
  "content-disposition",
  "cache-control",
  "x-guest-quota-remaining",
];

function pick(from: Headers, names: readonly string[]): Headers {
  const out = new Headers();
  for (const name of names) {
    const value = from.get(name);
    if (value !== null) out.set(name, value);
  }
  return out;
}

export function forwardRequestHeaders(incoming: Headers): Headers {
  return pick(incoming, REQUEST_HEADERS);
}

export function forwardResponseHeaders(upstream: Headers): Headers {
  const out = pick(upstream, RESPONSE_HEADERS);
  // Đăng nhập, đăng ký, đăng xuất đặt hoặc xóa cookie phiên; giữ từng Set-Cookie riêng
  for (const cookie of upstream.getSetCookie()) out.append("set-cookie", cookie);
  // Tắt buffer của proxy đứng trước (nginx, tunnel) để SSE tới trình duyệt từng sự kiện
  if (upstream.get("content-type")?.startsWith("text/event-stream")) {
    out.set("cache-control", "no-cache, no-transform");
    out.set("x-accel-buffering", "no");
  }
  return out;
}

// Thời gian chờ backend trả header. API thường quá 30 giây là backend đang treo (thường do kết nối
// PostgreSQL), trả 504 thay vì để giao diện quay mãi. Hỏi đáp không giới hạn vì LLM có thể chạy vài
// phút và /stream giữ kết nối suốt lúc chạy.
export const UPSTREAM_TIMEOUT_MS = 30_000;
const LONG_RUNNING = new Set(["invoke", "stream", "resume", "resume/stream"]);

export function upstreamTimeoutMs(path: readonly string[]): number | null {
  return LONG_RUNNING.has(path.join("/")) ? null : UPSTREAM_TIMEOUT_MS;
}
