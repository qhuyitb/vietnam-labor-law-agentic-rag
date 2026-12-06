// Trang văn bản `/documents/<mã>`: tách mã từ đường dẫn để `proxy.ts` kiểm với backend.

// Trang tĩnh gọi `notFound()`; `proxy.ts` chuyển (rewrite) mã không có sang đây để nhận HTTP 404
export const MISSING_DOCUMENT_SLUG = "not-found";
export const MISSING_DOCUMENT_PATH = `/documents/${MISSING_DOCUMENT_SLUG}`;

// "/documents/139264" -> "139264". null khi không phải trang một văn bản (danh sách `/documents`, trang
// `not-found`) hoặc mã không giải mã được; chuỗi rỗng không xảy ra vì mẫu cần một đoạn.
export function documentIdOf(pathname: string): string | null {
  const m = /^\/documents\/([^/]+)\/?$/.exec(pathname);
  if (!m) return null;
  let id: string;
  try {
    id = decodeURIComponent(m[1]);
  } catch {
    return null;
  }
  return id === MISSING_DOCUMENT_SLUG ? null : id;
}
