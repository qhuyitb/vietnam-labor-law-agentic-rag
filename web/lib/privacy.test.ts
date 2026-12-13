import assert from "node:assert/strict";
import { test } from "node:test";

import {
  COMPOSER_PRIVACY,
  CONSENT_LABEL,
  GUEST_HANDOFF_NOTE,
  GUEST_NOTE,
  GUEST_STORAGE_NOTE,
  REGISTER_NOTICE,
  RETENTION_DAYS,
} from "./privacy.ts";

test("thông báo đăng ký nêu đủ: lưu gì, để làm gì, giữ bao lâu, xóa ở đâu", () => {
  assert.match(REGISTER_NOTICE, /email/);
  assert.match(REGISTER_NOTICE, /thống kê/);
  assert.ok(REGISTER_NOTICE.includes(`${RETENTION_DAYS} ngày`));
  assert.match(REGISTER_NOTICE, /trang Thông tin cá nhân/);
  // Bản rút gọn: một câu trên form, phần chi tiết ở trang Giới thiệu
  assert.ok(REGISTER_NOTICE.length <= 140, `${REGISTER_NOTICE.length} ký tự`);
});

test("câu chữ cho khách và ô hỏi không hứa 'không lưu' khi câu hỏi vẫn được lưu", () => {
  const texts = [COMPOSER_PRIVACY, GUEST_NOTE, GUEST_HANDOFF_NOTE, GUEST_STORAGE_NOTE, REGISTER_NOTICE];
  for (const text of [...texts, CONSENT_LABEL]) {
    assert.doesNotMatch(text, /không được lưu|không lưu/i);
  }
  assert.match(COMPOSER_PRIVACY, /câu hỏi được lưu/);
});
