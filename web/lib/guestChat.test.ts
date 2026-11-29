import assert from "node:assert/strict";
import { test } from "node:test";

import type { Turn } from "./conversation.ts";
import { parseGuestChat, serializeGuestChat } from "./guestChat.ts";

const done: Turn = {
  id: 1,
  kind: "ask",
  text: "Thử việc tối đa bao lâu?",
  steps: [{ node: "filter_validity", kept: 3 } as Turn["steps"][number]],
  running: false,
  error: "lỗi",
};
const streaming: Turn = { id: 2, kind: "ask", text: "Câu đang chạy", steps: [], running: true };

test("lượt dở lưu như lượt đã dừng, bỏ các bước xử lý", () => {
  const raw = serializeGuestChat({ sessionId: "s-1", turns: [done, streaming], awaitingReply: true });
  const back = parseGuestChat(raw);
  assert.ok(back);
  assert.equal(back.sessionId, "s-1");
  assert.equal(back.awaitingReply, true);
  assert.deepEqual(
    back.turns.map((t) => [t.id, t.text, t.steps.length, t.running]),
    [
      [1, "Thử việc tối đa bao lâu?", 0, false],
      [2, "Câu đang chạy", 0, false],
    ],
  );
});

test("chuỗi hỏng hay sai dạng thì coi như không có", () => {
  assert.equal(parseGuestChat(null), null);
  assert.equal(parseGuestChat("{không phải json"), null);
  assert.equal(parseGuestChat(JSON.stringify({ v: 2, sessionId: "s", turns: [done] })), null);
  assert.equal(parseGuestChat(JSON.stringify({ v: 1, sessionId: 5, turns: [done] })), null);
  // Không còn lượt nào hợp lệ
  assert.equal(parseGuestChat(JSON.stringify({ v: 1, sessionId: "s", turns: [{ id: "x" }] })), null);
});
