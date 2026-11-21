// Nhóm danh sách hội thoại theo thời gian cập nhật cho thanh bên: Hôm nay, 7 ngày trước, Cũ hơn.

import { parseServerDate } from "./format.ts";
import type { ConversationSummary } from "./types.ts";

export interface HistoryGroup {
  label: string;
  items: ConversationSummary[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

// Mốc 0 giờ của ngày chứa `d`, theo giờ máy người xem
function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

// Giữ thứ tự backend trả (mới cập nhật nhất trước); bỏ nhóm rỗng
export function groupConversations(
  items: readonly ConversationSummary[],
  now: Date = new Date(),
): HistoryGroup[] {
  const today = startOfDay(now);
  const weekAgo = today - 7 * DAY_MS;
  const groups: HistoryGroup[] = [
    { label: "Hôm nay", items: [] },
    { label: "7 ngày trước", items: [] },
    { label: "Cũ hơn", items: [] },
  ];
  for (const item of items) {
    const t = parseServerDate(item.updated_at).getTime();
    // Giờ hỏng thì xếp vào "Cũ hơn" chứ không làm mất hội thoại
    const index = t >= today ? 0 : t >= weekAgo ? 1 : 2;
    groups[index].items.push(item);
  }
  return groups.filter((g) => g.items.length > 0);
}
