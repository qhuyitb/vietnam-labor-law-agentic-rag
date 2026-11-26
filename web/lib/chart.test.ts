import assert from "node:assert/strict";
import { test } from "node:test";

import { axisTicks, delta, formatMs, linePath, niceMax, pct, pointDelta, stackBars } from "./chart.ts";

test("niceMax", () => {
  assert.equal(niceMax(0), 1);
  assert.equal(niceMax(7), 10);
  assert.equal(niceMax(12), 20);
  assert.equal(niceMax(51), 100);
  assert.equal(niceMax(5), 5);
  assert.equal(niceMax(0.3), 0.5);
});

test("stackBars xếp từ dưới lên", () => {
  assert.deepEqual(stackBars([{ values: [2, 3] }], 100, 10), [[{ y: 80, h: 20 }, { y: 50, h: 30 }]]);
  assert.deepEqual(stackBars([{ values: [0, 0] }], 100, 10), [[{ y: 100, h: 0 }, { y: 100, h: 0 }]]);
});

test("linePath đứt đoạn ở null", () => {
  const p = linePath([0, null, 10], 100, 50, 10);
  assert.equal((p.match(/M/g) ?? []).length, 2);
  assert.equal(p, "M0,50 M100,0");
  assert.equal(linePath([0, 10], 100, 50, 10), "M0,50 L100,0");
  assert.equal(linePath([], 100, 50, 10), "");
});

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

test("axisTicks: bước tròn, số đếm không lẻ, rỗng vẫn có trục", () => {
  assert.deepEqual(axisTicks(0, true), [0, 1]);
  assert.deepEqual(axisTicks(7, true), [0, 2, 4, 6, 8]);
  assert.deepEqual(axisTicks(2, true), [0, 1, 2]);
  assert.deepEqual(axisTicks(40, true), [0, 10, 20, 30, 40]);
  assert.deepEqual(axisTicks(18400), [0, 5000, 10000, 15000, 20000]);
});
