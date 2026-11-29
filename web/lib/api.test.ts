import assert from "node:assert/strict";
import { test } from "node:test";

import {
  ApiFailure,
  errorFromBody,
  errorMessage,
  escalationsCsvUrl,
  escalationsQuery,
  handleMessage,
  query,
  signalsLostSession,
  streamMeta,
} from "./api.ts";
import type { StepEvent } from "./types.ts";

test("lỗi có cấu trúc của backend", () => {
  assert.deepEqual(
    errorFromBody(429, { status: 429, detail: "hỏi quá nhiều", retry_after_s: 30 }, "30"),
    { status: 429, detail: "hỏi quá nhiều", retry_after_s: 30 },
  );
  // Mã máy đọc (#159) giữ lại khi backend gửi
  const quota = { status: 429, detail: "Bạn đã dùng hết 5 câu hỏi", retry_after_s: 60, code: "guest_quota" };
  assert.equal(errorFromBody(429, quota, "60").code, "guest_quota");
});

test("422 của FastAPI và thân không phải JSON", () => {
  const e422 = (loc: string[], type?: string) =>
    errorFromBody(422, { detail: [{ loc, type }] }, null).detail;
  assert.equal(e422(["body", "question"]), "Nội dung không được để trống.");
  assert.equal(e422(["body", "email"]), "Email không hợp lệ.");
  assert.equal(e422(["body", "password"], "string_too_short"), "Mật khẩu phải có ít nhất 8 ký tự.");
  assert.equal(e422(["body", "new_password"], "string_too_short"), "Mật khẩu phải có ít nhất 8 ký tự.");
  assert.equal(e422(["query", "page"]), "Dữ liệu gửi lên không hợp lệ.");
  assert.equal(e422(["body", "reason"]), "Lý do tối đa 500 ký tự.");
  assert.equal(e422(["body", "note"]), "Ghi chú tối đa 1000 ký tự.");
  assert.deepEqual(errorFromBody(502, null, "5"), {
    status: 502,
    detail: "Lỗi HTTP 502.",
    retry_after_s: 5,
  });
});

test("sự kiện step, result, error", () => {
  const steps: StepEvent[] = [];
  const onStep = (s: StepEvent) => steps.push(s);
  assert.equal(handleMessage({ event: "step", data: '{"node":"filter_validity","kept":3}' }, onStep), null);
  assert.deepEqual(steps, [{ node: "filter_validity", kept: 3 }]);
  const answer = handleMessage({ event: "result", data: '{"outcome":"refused"}' }, onStep);
  assert.equal(answer?.outcome, "refused");
  assert.throws(
    () => handleMessage({ event: "error", data: '{"status":503,"detail":"GPU tắt","retry_after_s":null}' }, onStep),
    (e: unknown) => e instanceof ApiFailure && e.error.status === 503,
  );
});

test("đọc số câu khách còn lại từ header", () => {
  assert.equal(streamMeta(new Headers({ "x-guest-quota-remaining": "2" })).guestQuotaRemaining, 2);
  assert.equal(streamMeta(new Headers()).guestQuotaRemaining, null);
  assert.equal(streamMeta(new Headers({ "x-guest-quota-remaining": "-1" })).guestQuotaRemaining, null);
  assert.equal(streamMeta(new Headers({ "x-guest-quota-remaining": "abc" })).guestQuotaRemaining, null);
});

test("câu báo lỗi cho người dùng", () => {
  const limited = new ApiFailure({ status: 429, detail: "x", retry_after_s: 12 });
  assert.match(errorMessage(limited), /12 giây/);
  const down = new ApiFailure({ status: 503, detail: "không gọi được LLM", retry_after_s: null });
  assert.match(errorMessage(down), /không gọi được LLM/);
  assert.equal(errorMessage(new TypeError("fetch failed")), "Không kết nối được tới máy chủ.");
  const locked = new ApiFailure({ status: 403, detail: "tài khoản đã bị khóa", retry_after_s: null });
  assert.equal(errorMessage(locked), "Tài khoản đã bị khóa");
  // Khách hết hạn mức (#159): mời đăng nhập, không báo "thao tác quá nhanh"
  const quota = new ApiFailure({
    status: 429,
    detail: "Bạn đã dùng hết 5 câu hỏi miễn phí trong 24 giờ. Đăng nhập để hỏi tiếp.",
    retry_after_s: 3600,
    code: "guest_quota",
  });
  assert.match(errorMessage(quota), /Đăng nhập để hỏi tiếp/);
  assert.doesNotMatch(errorMessage(quota), /quá nhanh/);
});

test("query bỏ tham số rỗng", () => {
  assert.equal(query({ q: "", status: "all", role: undefined, page: 2 }), "?status=all&page=2");
  assert.equal(query({ disabled: null, conflict: true }), "?conflict=true");
  assert.equal(query({}), "");
});

test("query của hàng đợi leo thang", () => {
  assert.equal(escalationsQuery({ page: 2, pageSize: 20 }), "page=2&page_size=20");
  assert.equal(escalationsQuery({ reason: "out_of_scope", csv: true }), "reason=out_of_scope&format=csv");
  assert.equal(
    escalationsQuery({ resolved: false, page: 1, pageSize: 20 }),
    "resolved=false&page=1&page_size=20",
  );
  // Thứ tự mặc định (gặp gần nhất) không cần gửi; cách khác thì gửi, cả khi xuất CSV
  assert.equal(escalationsQuery({ sort: "last_seen", page: 1, pageSize: 20 }), "page=1&page_size=20");
  assert.equal(
    escalationsQuery({ sort: "occurrences", csv: true }),
    "sort=occurrences&format=csv",
  );
});

test("query hàng đợi có actionable và resolved dạng bool", () => {
  assert.equal(
    escalationsQuery({ actionable: true, resolved: true, page: 1, pageSize: 20 }),
    "resolved=true&actionable=true&page=1&page_size=20",
  );
  assert.equal(escalationsCsvUrl({ reason: "retrieval_miss" }), "/api/admin/escalations?reason=retrieval_miss&format=csv");
});

test("401 nào là mất phiên", () => {
  assert.equal(signalsLostSession("conversations", 401), true);
  assert.equal(signalsLostSession("admin/users", 401), true);
  // sai mật khẩu, chưa đăng nhập: kết quả bình thường của API tài khoản
  assert.equal(signalsLostSession("auth/login", 401), false);
  assert.equal(signalsLostSession("auth/me", 401), false);
  assert.equal(signalsLostSession("conversations", 404), false);
});

test("câu báo khi máy chủ không phản hồi", () => {
  assert.match(errorMessage(new DOMException("x", "TimeoutError")), /không phản hồi/);
});
