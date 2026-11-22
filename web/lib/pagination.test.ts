import assert from "node:assert/strict";
import { test } from "node:test";

import { pageItems } from "./pagination.ts";

test("một trang thì chỉ có trang 1", () => {
  assert.deepEqual(pageItems(1, 1), [1]);
  assert.deepEqual(pageItems(1, 0), [1]);
});

test("ít trang thì hiện hết, không dấu …", () => {
  assert.deepEqual(pageItems(2, 5), [1, 2, 3, 4, 5]);
});

test("đang ở giữa nhiều trang: trang đầu, cuối, hai bên trang hiện tại", () => {
  assert.deepEqual(pageItems(6, 108), [1, null, 5, 6, 7, null, 108]);
});

test("gần đầu và gần cuối", () => {
  assert.deepEqual(pageItems(1, 108), [1, 2, null, 108]);
  assert.deepEqual(pageItems(108, 108), [1, null, 107, 108]);
  assert.deepEqual(pageItems(3, 108), [1, 2, 3, 4, null, 108]);
});

test("hở một trang thì hiện trang đó thay cho dấu …", () => {
  assert.deepEqual(pageItems(4, 10), [1, 2, 3, 4, 5, null, 10]);
});
