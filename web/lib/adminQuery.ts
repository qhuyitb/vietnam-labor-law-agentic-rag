// Bộ lọc của các trang quản trị nằm trên URL (?page=2&outcome=answered): đọc có kiểm, giá trị sai
// hoặc lạ rơi về mặc định để URL gõ tay không làm trang lỗi; ghi bỏ khóa bằng mặc định cho URL ngắn.

export type FieldSpec =
  | { kind: "int"; min?: number }
  | { kind: "enum"; values: readonly string[] }
  | { kind: "string" }
  | { kind: "bool" }
  | { kind: "date" };

const INT = /^\d{1,9}$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

function readField(raw: string | null, fallback: unknown, spec: FieldSpec): unknown {
  if (raw === null) return fallback;
  switch (spec.kind) {
    case "int": {
      if (!INT.test(raw)) return fallback;
      const n = Number(raw);
      return n >= (spec.min ?? 0) ? n : fallback;
    }
    case "enum":
      if (!spec.values.includes(raw)) return fallback;
      return typeof fallback === "number" ? Number(raw) : raw;
    case "bool":
      return raw === "true" ? true : raw === "false" ? false : fallback;
    case "date":
      return DATE.test(raw) ? raw : fallback;
    case "string":
      return raw;
  }
}

export function readFilters<T extends Record<string, unknown>>(
  params: URLSearchParams,
  defaults: T,
  spec: Record<keyof T, FieldSpec>,
): T {
  const out: Record<string, unknown> = {};
  for (const key of Object.keys(defaults)) {
    out[key] = readField(params.get(key), defaults[key], spec[key]);
  }
  return out as T;
}

// "" khi mọi khóa bằng mặc định, ngược lại "?a=1&b=x" theo thứ tự khóa của `filters`
export function writeFilters<T extends Record<string, unknown>>(filters: T, defaults: T): string {
  const q = new URLSearchParams();
  for (const key of Object.keys(filters)) {
    if (filters[key] !== defaults[key]) q.set(key, String(filters[key]));
  }
  const text = q.toString();
  return text ? `?${text}` : "";
}

// Đích sau khi đăng nhập ở /admin/login (`?next=`): chỉ nhận đường dẫn tương đối trong khu quản trị,
// để link đăng nhập không bị dùng chuyển người dùng sang trang khác (open redirect). Sai thì về /admin.
export function safeAdminNext(next: string | null): string {
  if (!next || !/^\/admin(?:[/?]|$)/.test(next) || next.includes("\\")) return "/admin";
  if (/^\/admin\/login(?:[/?]|$)/.test(next)) return "/admin";
  return next;
}
