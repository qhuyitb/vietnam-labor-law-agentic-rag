import assert from "node:assert/strict";
import { test } from "node:test";

import { SseParser } from "./sse.ts";

// Thân thật của sse-starlette: xuống dòng "\r\n", ping là dòng chú thích
const BODY =
  'event: step\r\ndata: {"node":"intake"}\r\n\r\n' +
  ": ping - 2026-11-04 10:00:00\r\n\r\n" +
  'event: result\r\ndata: {"outcome":"answered"}\r\n\r\n';

test("tách sự kiện, bỏ ping", () => {
  const p = new SseParser();
  assert.deepEqual(p.push(BODY), [
    { event: "step", data: '{"node":"intake"}' },
    { event: "result", data: '{"outcome":"answered"}' },
  ]);
  assert.deepEqual(p.flush(), []);
});

test("cắt ở mọi vị trí vẫn ra đúng sự kiện, kể cả giữa \\r và \\n", () => {
  for (let cut = 1; cut < BODY.length; cut++) {
    const p = new SseParser();
    const got = [...p.push(BODY.slice(0, cut)), ...p.push(BODY.slice(cut)), ...p.flush()];
    assert.deepEqual(
      got.map((m) => m.event),
      ["step", "result"],
      `cắt ở ký tự ${cut}`,
    );
  }
});

test("từng ký tự một", () => {
  const p = new SseParser();
  const got = [...BODY].flatMap((ch) => p.push(ch));
  assert.equal(got.length, 2);
  assert.equal(got[1].data, '{"outcome":"answered"}');
});

test("nhiều dòng data nối bằng xuống dòng, thiếu event thì là message", () => {
  const p = new SseParser();
  assert.deepEqual(p.push("data: a\ndata: b\n\n"), [{ event: "message", data: "a\nb" }]);
});

test("sự kiện cuối không có dòng trống vẫn được trả khi flush", () => {
  const p = new SseParser();
  assert.deepEqual(p.push('event: error\ndata: {"status":503}'), []);
  assert.deepEqual(p.flush(), [{ event: "error", data: '{"status":503}' }]);
});
