// Dãy số trang hiện trên thanh chuyển trang: luôn có trang đầu, trang cuối và hai trang quanh trang
// hiện tại; chỗ bị bỏ qua là null (hiện dấu "…"). Ví dụ trang 6/108: 1 … 5 6 7 … 108.
export function pageItems(current: number, total: number): (number | null)[] {
  if (total <= 1) return [1];
  const wanted = new Set([1, total, current - 1, current, current + 1]);
  const pages = [...wanted].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
  const items: (number | null)[] = [];
  pages.forEach((p, i) => {
    // Hở đúng một trang thì hiện luôn trang đó thay vì dấu "…" (… chỉ thay cho từ hai trang trở lên)
    if (i > 0 && p - pages[i - 1] === 2) items.push(p - 1);
    else if (i > 0 && p - pages[i - 1] > 2) items.push(null);
    items.push(p);
  });
  return items;
}
