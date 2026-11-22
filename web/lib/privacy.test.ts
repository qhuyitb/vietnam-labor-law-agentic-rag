import assert from "node:assert/strict";
import { test } from "node:test";

import {
  COMPOSER_PRIVACY,
  CONSENT_LABEL,
  GUEST_NOTE,
  REGISTER_NOTICE,
  RETENTION_DAYS,
} from "./privacy.ts";

test("thông báo đăng ký nêu đủ: lưu gì, để làm gì, giữ bao lâu, xóa ở đâu", () => {
  assert.match(REGISTER_NOTICE, /email/);
  assert.match(REGISTER_NOTICE, /thống kê/);
  assert.ok(REGISTER_NOTICE.includes(`${RETENTION_DAYS} ngày`));
  assert.match(REGISTER_NOTICE, /trang Hồ sơ/);
});

test("câu chữ cho khách và ô hỏi không hứa 'không lưu' khi câu hỏi vẫn được lưu", () => {
  for (const text of [COMPOSER_PRIVACY, GUEST_NOTE, REGISTER_NOTICE, CONSENT_LABEL]) {
    assert.doesNotMatch(text, /không được lưu|không lưu/i);
  }
  assert.match(COMPOSER_PRIVACY, /câu hỏi được lưu/);
});
