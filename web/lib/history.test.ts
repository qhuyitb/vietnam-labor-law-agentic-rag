import assert from "node:assert/strict";
import { test } from "node:test";

import { groupConversations } from "./history.ts";
import type { ConversationSummary } from "./types.ts";

const conv = (id: string, updated: string): ConversationSummary => ({
  id,
  title: id,
  created_at: updated,
  updated_at: updated,
});

test("nhóm Hôm nay, 7 ngày trước, Cũ hơn theo giờ máy xem; bỏ nhóm rỗng", () => {
  // Giờ backend là UTC không kèm múi giờ; mốc "hôm nay" tính theo giờ máy chạy test
  const now = new Date(2026, 10, 7, 15, 0);
  const iso = (d: Date) => d.toISOString().replace("Z", "");
  const groups = groupConversations(
    [
      conv("sang-nay", iso(new Date(2026, 10, 7, 0, 5))),
      conv("hom-qua", iso(new Date(2026, 10, 6, 23, 59))),
      conv("6-ngay", iso(new Date(2026, 10, 1, 9, 0))),
      conv("thang-truoc", iso(new Date(2026, 9, 1, 9, 0))),
      conv("hong", "khong-phai-ngay"),
    ],
    now,
  );
  assert.deepEqual(
    groups.map((g) => [g.label, g.items.map((i) => i.id)]),
    [
      ["Hôm nay", ["sang-nay"]],
      ["7 ngày trước", ["hom-qua", "6-ngay"]],
      ["Cũ hơn", ["thang-truoc", "hong"]],
    ],
  );
  assert.deepEqual(groupConversations([], now), []);
});
