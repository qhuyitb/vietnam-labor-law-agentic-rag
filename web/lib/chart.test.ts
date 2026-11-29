import assert from "node:assert/strict";
import { test } from "node:test";

import { delta, formatMs, pct, pointDelta } from "./chart.ts";

test("pct", () => {
  assert.equal(pct(0, 0), "—");
  assert.equal(pct(71, 100), "71%");
  assert.equal(pct(1, 3), "33%");
});

test("delta", () => {
  assert.equal(delta(0, 0).dir, "flat");
  assert.deepEqual(delta(5, 0), { text: "mới", dir: "up" });
  assert.equal(delta(90, 100).text, "−10%");
  assert.equal(delta(90, 100).dir, "down");
  assert.equal(delta(112, 100).text, "+12%");
  assert.deepEqual(delta(100, 100), { text: "0%", dir: "flat" });
  assert.deepEqual(delta(0, 4), { text: "−100%", dir: "down" });
});

test("formatMs", () => {
  assert.equal(formatMs(18400), "18,4 s");
  assert.equal(formatMs(1000), "1,0 s");
  assert.equal(formatMs(850.4), "850 ms");
  assert.equal(formatMs(null), "—");
});

test("pointDelta theo điểm phần trăm, kỳ rỗng thì —", () => {
  assert.deepEqual(pointDelta(71, 100, 68, 100), { text: "+3 điểm", dir: "up" });
  assert.deepEqual(pointDelta(1, 10, 3, 10), { text: "−20 điểm", dir: "down" });
  assert.deepEqual(pointDelta(5, 10, 1, 2), { text: "0 điểm", dir: "flat" });
  assert.deepEqual(pointDelta(0, 0, 3, 10), { text: "—", dir: "flat" });
  assert.deepEqual(pointDelta(3, 10, 0, 0), { text: "—", dir: "flat" });
});

