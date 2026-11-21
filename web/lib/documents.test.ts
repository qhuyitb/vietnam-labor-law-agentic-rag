import assert from "node:assert/strict";
import { test } from "node:test";

import { documentIdOf, MISSING_DOCUMENT_PATH } from "./documents.ts";
import { isValidId } from "./proxy.ts";

test("lấy mã văn bản từ đường dẫn trang", () => {
  assert.equal(documentIdOf("/van-ban/139264"), "139264");
  assert.equal(documentIdOf("/van-ban/139264/"), "139264");
  assert.equal(documentIdOf("/van-ban/vbpl%3A123"), "vbpl:123");
  // Không phải trang một văn bản
  assert.equal(documentIdOf("/van-ban"), null);
  assert.equal(documentIdOf("/van-ban/139264/dieu-25"), null);
  assert.equal(documentIdOf("/gioi-thieu"), null);
  // Trang đích của lần chuyển hướng 404 không được kiểm lại
  assert.equal(documentIdOf(MISSING_DOCUMENT_PATH), null);
  assert.equal(documentIdOf("/van-ban/%E0%A4%A"), null);
});

test("mã sai định dạng bị coi là không có, '.' và '..' không lọt", () => {
  assert.ok(isValidId("139264") && isValidId("vbpl:123") && isValidId("45_2019.QH14"));
  for (const bad of [".", "..", "", "a/b", "a b", "x".repeat(65), "<script>"]) {
    assert.equal(isValidId(bad), false, bad);
  }
});
