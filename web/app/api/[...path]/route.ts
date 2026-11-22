// Proxy cùng origin tới backend FastAPI. `API_URL` đọc lúc chạy (không phải lúc build), nên một
// image Docker dùng được cho mọi nơi đặt backend. Body trả về được chuyển nguyên dạng stream để
// SSE của /stream tới trình duyệt từng sự kiện. Cookie phiên đăng nhập đi qua hai chiều, nên với
// trình duyệt nó là cookie của chính giao diện.

import type { NextRequest } from "next/server";

import {
  forwardRequestHeaders,
  forwardResponseHeaders,
  forwardsBody,
  targetUrl,
  upstreamTimeoutMs,
} from "@/lib/proxy.ts";

function error(status: number, detail: string): Response {
  return Response.json({ status, detail, retry_after_s: null }, { status });
}

async function forward(
  request: NextRequest,
  ctx: { params: Promise<{ path: string[] }> },
): Promise<Response> {
  const apiUrl = process.env.API_URL;
  if (!apiUrl) return error(500, "chưa đặt biến môi trường API_URL cho giao diện");
  const { path } = await ctx.params;
  const url = targetUrl(apiUrl, path, request.method, request.nextUrl.search);
  if (!url) return error(404, "không có endpoint này");
  const hasBody = forwardsBody(request.method, request.headers);
  const timeoutMs = upstreamTimeoutMs(path);
  // Người dùng đóng tab thì hủy; API thường quá hạn cũng hủy
  const signal =
    timeoutMs === null
      ? request.signal
      : AbortSignal.any([request.signal, AbortSignal.timeout(timeoutMs)]);
  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: request.method,
      headers: forwardRequestHeaders(request.headers),
      body: hasBody ? await request.text() : undefined,
      cache: "no-store",
      redirect: "manual",
      signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "TimeoutError") {
      return error(504, `backend không phản hồi sau ${(timeoutMs ?? 0) / 1000} giây`);
    }
    return error(502, "giao diện không kết nối được backend ở API_URL");
  }
  return new Response(upstream.body, {
    status: upstream.status,
    headers: forwardResponseHeaders(upstream.headers),
  });
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST };
