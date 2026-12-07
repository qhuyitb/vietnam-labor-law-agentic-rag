import assert from "node:assert/strict";
import { test } from "node:test";

import { confirmError, isEmail, newPasswordError, passwordPairOk } from "./validation.ts";

test("email: nhận dạng thường, chặn dạng backend cũng chặn", () => {
  for (const ok of ["an@example.com", " An.Nguyen+1@mail.co.vn ", "a_b-c@sub.domain.org"]) {
    assert.ok(isEmail(ok), ok);
  }
  for (const bad of ["qhuy@gmai.c", "a..b@example.com", ".a@example.com", "a@example", "a b@example.com", ""]) {
    assert.ok(!isEmail(bad), bad);
  }
});

test("email: chặn tên miền gõ nhầm, vẫn nhận tên miền thật", () => {
  for (const bad of ["a@gmail.co", "a@gmail.xom", "A@Gmail.Con", "a@gmail.com.vn", "a@gmai.com", "a@gmial.com", "a@yahoo.co", "a@congty.xom"]) {
    assert.ok(!isEmail(bad), bad);
  }
  for (const ok of ["a@gmail.com", "A@Gmail.COM", "a@congty.co", "a@yahoo.com.vn", "a@hotmail.co.uk", "a@outlook.fr", "a@stu.ptit.edu.vn"]) {
    assert.ok(isEmail(ok), ok);
  }
});

test("mật khẩu mới: đủ 8 ký tự, không toàn khoảng trắng, khác mật khẩu hiện tại", () => {
  assert.equal(newPasswordError(""), null);
  assert.match(newPasswordError("        ") ?? "", /khoảng trắng/);
  assert.match(newPasswordError("1234567") ?? "", /ít nhất 8/);
  assert.equal(newPasswordError("12345678"), null);
  assert.match(newPasswordError("mat-khau-cu", "mat-khau-cu") ?? "", /khác mật khẩu hiện tại/);
});

test("nhập lại mật khẩu: chưa gõ thì chưa báo, lệch thì báo", () => {
  assert.equal(confirmError("mat-khau-1", ""), null);
  assert.match(confirmError("mat-khau-1", "mat-khau-2") ?? "", /chưa khớp/);
  assert.equal(confirmError("mat-khau-1", "mat-khau-1"), null);
});

test("cặp mật khẩu chỉ hợp lệ khi đủ dài, khớp và khác mật khẩu cũ", () => {
  assert.ok(passwordPairOk("mat-khau-1", "mat-khau-1"));
  assert.ok(!passwordPairOk("mat-khau-1", "mat-khau-"));
  assert.ok(!passwordPairOk("ngan", "ngan"));
  assert.ok(!passwordPairOk("mat-khau-1", "mat-khau-1", "mat-khau-1"));
  assert.ok(!passwordPairOk("", ""));
});
