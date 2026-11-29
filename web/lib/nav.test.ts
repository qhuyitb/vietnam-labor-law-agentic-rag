import assert from "node:assert/strict";
import { test } from "node:test";

import { safeNext } from "./nav.ts";

test("safeNext chỉ nhận đường dẫn tương đối trong trang công khai", () => {
  assert.equal(safeNext("/chat"), "/chat");
  assert.equal(safeNext("/chat?c=abc"), "/chat?c=abc");
  assert.equal(safeNext("/documents/139264?article=98"), "/documents/139264?article=98");
  // Thiếu, rỗng: về đích mặc định
  assert.equal(safeNext(null), "/chat");
  assert.equal(safeNext(""), "/chat");
  assert.equal(safeNext(undefined, "/"), "/");
  // Chuyển ra ngoài
  assert.equal(safeNext("//evil.com"), "/chat");
  assert.equal(safeNext("https://evil.com/chat"), "/chat");
  assert.equal(safeNext("/\\evil.com"), "/chat");
  assert.equal(safeNext("/\t/evil.com"), "/chat");
  assert.equal(safeNext("javascript:alert(1)"), "/chat");
  // Vòng lặp đăng nhập và khu quản trị (có trang đăng nhập riêng)
  assert.equal(safeNext("/login"), "/chat");
  assert.equal(safeNext("/register?next=/chat"), "/chat");
  assert.equal(safeNext("/admin/users"), "/chat");
  // Tên bắt đầu giống nhưng là trang khác thì vẫn nhận
  assert.equal(safeNext("/loginx"), "/loginx");
});
