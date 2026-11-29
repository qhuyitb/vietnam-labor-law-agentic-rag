// Kiểm mã văn bản TRƯỚC khi trang `/documents/<mã>` bắt đầu stream. Trang chạy với cacheComponents nên
// phản hồi bắt đầu bằng mã 200 từ khung tải; `notFound()` gọi sau đó chỉ đổi nội dung (và thêm
// `noindex`), không đổi được mã (review #133). Mã nào backend báo 404 (không có trong kho, hoặc đã
// ngừng sử dụng) thì chuyển sang trang `notFound()` tĩnh để nhận HTTP 404; vẫn hiện "Không tìm thấy
// văn bản". Backend tắt hay chậm thì cho qua, trang tự báo lỗi như cũ.

import { NextResponse, type NextRequest } from "next/server";

import { documentIdOf, MISSING_DOCUMENT_PATH } from "@/lib/documents.ts";
import { isValidId, targetUrl } from "@/lib/proxy.ts";

export const config = { matcher: "/documents/:docId" };

// Chờ ngắn: kiểm tra chặn việc vẽ trang
const CHECK_TIMEOUT_MS = 3000;

function missing(request: NextRequest): NextResponse {
  return NextResponse.rewrite(new URL(MISSING_DOCUMENT_PATH, request.url));
}

export async function proxy(request: NextRequest): Promise<NextResponse> {
  const id = documentIdOf(request.nextUrl.pathname);
  if (id === null) return NextResponse.next();
  if (!isValidId(id)) return missing(request);
  const apiUrl = process.env.API_URL;
  const url = apiUrl ? targetUrl(apiUrl, ["public", "documents", id], "GET", "") : null;
  if (!url) return NextResponse.next();
  try {
    const res = await fetch(url, {
      cache: "no-store",
      signal: AbortSignal.timeout(CHECK_TIMEOUT_MS),
    });
    // Chỉ cần mã trạng thái; bỏ thân (mục lục Điều và quan hệ của văn bản dài)
    void res.body?.cancel();
    if (res.status === 404) return missing(request);
  } catch {
    // backend tắt hoặc quá chậm: để trang tự báo lỗi
  }
  return NextResponse.next();
}
