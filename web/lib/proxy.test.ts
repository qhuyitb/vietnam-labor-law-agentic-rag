import assert from "node:assert/strict";
import { test } from "node:test";

import {
  forwardRequestHeaders,
  forwardsBody,
  forwardResponseHeaders,
  isAllowed,
  targetUrl,
  upstreamTimeoutMs,
} from "./proxy.ts";

test("chỉ chuyển tiếp endpoint và method được phép", () => {
  assert.equal(
    targetUrl("http://127.0.0.1:8090", ["stream"], "POST", "")?.href,
    "http://127.0.0.1:8090/stream",
  );
  assert.equal(
    targetUrl("http://api:8090/", ["admin", "escalations"], "GET", "?reason=out_of_scope&page=2")
      ?.href,
    "http://api:8090/admin/escalations?reason=out_of_scope&page=2",
  );
  assert.equal(targetUrl("http://api:8090", ["stream"], "GET", ""), null);
  assert.equal(
    targetUrl("http://api:8090", ["resume", "stream"], "POST", "")?.href,
    "http://api:8090/resume/stream",
  );
  assert.equal(targetUrl("http://api:8090", ["docs"], "GET", ""), null);
  assert.equal(targetUrl("http://api:8090", ["admin", "..", "docs"], "GET", ""), null);
  assert.equal(targetUrl("http://api:8090", ["admin"], "GET", ""), null);
});

test("giữ đường dẫn con của API_URL", () => {
  assert.equal(
    targetUrl("http://host/lawrag", ["invoke"], "POST", "")?.href,
    "http://host/lawrag/invoke",
  );
});

test("endpoint tài khoản, hội thoại và quản trị", () => {
  const ok: [string, string][] = [
    ["auth/login", "POST"],
    ["auth/register", "POST"],
    ["auth/logout", "POST"],
    ["auth/change-password", "POST"],
    ["auth/verify-email", "POST"],
    ["auth/resend-verification", "POST"],
    ["auth/forgot-password", "POST"],
    ["auth/reset-password", "POST"],
    ["auth/me", "GET"],
    ["auth/me", "PATCH"],
    ["auth/me", "DELETE"],
    ["conversations", "GET"],
    ["conversations/3f2a-9c", "GET"],
    ["conversations/3f2a-9c", "PATCH"],
    ["conversations/3f2a-9c", "DELETE"],
    ["admin/users", "GET"],
    ["admin/users/12/lock", "POST"],
    ["admin/users/12/unlock", "POST"],
    ["admin/documents", "GET"],
    ["admin/documents/vbpl:123", "GET"],
    ["admin/documents/vbpl:123/disable", "POST"],
    ["admin/documents/vbpl:123/enable", "POST"],
    ["admin/actions", "GET"],
    ["admin/escalations/9", "PATCH"],
    ["admin/feedback/stats", "GET"],
    ["admin/feedback/answers", "GET"],
    ["admin/feedback/site", "GET"],
    ["admin/feedback/answers/7", "PATCH"],
    ["admin/feedback/site/7", "PATCH"],
    ["feedback/answers", "POST"],
    ["feedback/site", "POST"],
    ["feedback/answers/7", "DELETE"],
    ["public/stats", "GET"],
    ["public/documents", "GET"],
    ["public/document-types", "GET"],
    ["public/documents/139264", "GET"],
    ["public/articles/139264:98", "GET"],
    ["ready", "GET"],
  ];
  for (const [path, method] of ok) assert.ok(isAllowed(path.split("/"), method), `${method} ${path}`);
  const blocked: [string, string][] = [
    ["auth/sessions", "GET"],
    ["conversations", "DELETE"],
    ["admin/users/abc/lock", "POST"],
    ["admin/users/12/lock", "GET"],
    ["admin/users/12", "DELETE"],
    ["admin/documents/x/delete", "POST"],
    ["conversations/..", "GET"],
    ["admin/documents/.", "GET"],
    ["admin/escalations/9", "DELETE"],
    ["admin/escalations/abc", "PATCH"],
    ["feedback/answers", "GET"],
    ["feedback/site/3", "DELETE"],
    ["admin/feedback/answers/7", "DELETE"],
    ["public/documents/1", "POST"],
    ["public/articles", "GET"],
  ];
  for (const [path, method] of blocked) {
    assert.ok(!isAllowed(path.split("/"), method), `${method} ${path}`);
  }
});

test("mã hóa từng đoạn đường dẫn", () => {
  assert.equal(
    targetUrl("http://api:8090", ["admin", "documents", "vbpl:1"], "GET", "")?.href,
    "http://api:8090/admin/documents/vbpl%3A1",
  );
});

test("chỉ chuyển header cần thiết: cookie phiên và IP người dùng", () => {
  const out = forwardRequestHeaders(
    new Headers({
      "content-type": "application/json",
      authorization: "Bearer x",
      cookie: "lawrag_session=abc",
      host: "ui",
      "cf-connecting-ip": "203.0.113.5",
    }),
  );
  assert.equal(out.get("cookie"), "lawrag_session=abc");
  assert.equal(out.get("cf-connecting-ip"), "203.0.113.5");
  assert.equal(out.get("authorization"), null);
  assert.equal(out.get("host"), null);
});

test("giữ riêng từng Set-Cookie của backend", () => {
  const upstream = new Headers();
  upstream.append("set-cookie", "lawrag_session=new; HttpOnly; Path=/; SameSite=lax");
  upstream.append("set-cookie", "other=1; Path=/");
  const out = forwardResponseHeaders(upstream);
  assert.deepEqual(out.getSetCookie(), [
    "lawrag_session=new; HttpOnly; Path=/; SameSite=lax",
    "other=1; Path=/",
  ]);
});

test("SSE tắt buffer, giữ Retry-After và tên file CSV", () => {
  const sse = forwardResponseHeaders(new Headers({ "content-type": "text/event-stream" }));
  assert.equal(sse.get("x-accel-buffering"), "no");
  assert.match(sse.get("cache-control") ?? "", /no-transform/);
  const limited = forwardResponseHeaders(
    new Headers({ "content-type": "application/json", "retry-after": "30", server: "uvicorn" }),
  );
  assert.equal(limited.get("retry-after"), "30");
  // Số lượt còn lại của khách (#159) phải tới được trình duyệt
  const guest = forwardResponseHeaders(new Headers({ "x-guest-quota-remaining": "2" }));
  assert.equal(guest.get("x-guest-quota-remaining"), "2");
  assert.equal(limited.get("server"), null);
  assert.equal(limited.get("x-accel-buffering"), null);
  const csv = forwardResponseHeaders(
    new Headers({ "content-disposition": 'attachment; filename="escalations.csv"' }),
  );
  assert.match(csv.get("content-disposition") ?? "", /escalations\.csv/);
});

test("hỏi đáp không giới hạn thời gian, API khác chờ tối đa 30 giây", () => {
  for (const p of ["invoke", "stream", "resume"]) assert.equal(upstreamTimeoutMs([p]), null);
  assert.equal(upstreamTimeoutMs(["resume", "stream"]), null);
  assert.equal(upstreamTimeoutMs(["auth", "login"]), 30_000);
  assert.equal(upstreamTimeoutMs(["admin", "documents"]), 30_000);
});

test("chỉ DELETE có thân (xóa tài khoản kèm mật khẩu) mới chuyển thân lên backend", () => {
  const json = new Headers({ "content-type": "application/json" });
  assert.equal(forwardsBody("POST", new Headers()), true);
  assert.equal(forwardsBody("PATCH", json), true);
  assert.equal(forwardsBody("DELETE", json), true);
  // Xóa hội thoại, xóa đánh giá: không có thân, không gửi thân rỗng
  assert.equal(forwardsBody("DELETE", new Headers()), false);
  assert.equal(forwardsBody("GET", json), false);
});


test("endpoint thống kê và câu hỏi quản trị chỉ GET", () => {
  for (const path of [
    "admin/stats",
    "admin/counts",
    "admin/queries",
    "admin/queries/12",
    "admin/escalations/12",
  ]) {
    assert.equal(isAllowed(path.split("/"), "GET"), true, path);
    assert.equal(isAllowed(path.split("/"), "POST"), false, path);
  }
  assert.equal(isAllowed(["admin", "escalations", "12"], "PATCH"), true);
  assert.equal(isAllowed(["admin", "queries", "abc"], "GET"), false);
});
