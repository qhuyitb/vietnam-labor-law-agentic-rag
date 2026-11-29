// Đích sau khi đăng nhập ở trang công khai (`/login?next=`, #160). Chỉ nhận đường dẫn tương đối trong
// trang công khai để link đăng nhập không bị dùng chuyển người dùng sang trang khác (open redirect),
// giống `safeAdminNext` của khu quản trị. Sai hay thiếu thì về `fallback`.

const BLOCKED = /^\/(?:login|register|admin)(?:[/?#]|$)/;

export function safeNext(next: string | null | undefined, fallback = "/chat"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//")) return fallback;
  // Dấu "\" bị một số trình duyệt hiểu như "/" ("/\evil.com" thành "//evil.com"); ký tự điều khiển
  // (tab, xuống dòng) bị trình duyệt bỏ đi nên cũng ghép ra được "//"
  if (/[\\\u0000-\u001f\u007f]/.test(next)) return fallback;
  if (BLOCKED.test(next)) return fallback;
  return next;
}
