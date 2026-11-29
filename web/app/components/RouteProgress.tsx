"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

// Thanh tiến trình mảnh ở đỉnh trang khi chuyển trang. App Router không có sự kiện "bắt đầu chuyển
// trang", nên bắt đầu khi bấm link nội bộ (hoặc Back/Forward) và kết thúc khi đường dẫn đổi xong.
// Chỉ hiện nếu chờ quá 150 ms: chạy local chuyển trang gần như tức thì nên không nháy; khi deploy
// (mạng chậm, máy chủ dựng trang lâu) người dùng thấy trang đang tải thay vì tưởng bấm không ăn.
const SHOW_AFTER_MS = 150;
// Lỡ chuyển trang không xong (link lỗi, bị hủy) thì tự tắt, không để thanh treo mãi
const GIVE_UP_MS = 15000;

type State = "idle" | "loading" | "done";

export function RouteProgress() {
  const pathname = usePathname();
  const search = useSearchParams();
  const [state, setState] = useState<State>("idle");
  const showTimer = useRef<number | undefined>(undefined);
  const giveUpTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    const start = () => {
      window.clearTimeout(showTimer.current);
      window.clearTimeout(giveUpTimer.current);
      showTimer.current = window.setTimeout(() => setState("loading"), SHOW_AFTER_MS);
      giveUpTimer.current = window.setTimeout(() => setState("idle"), GIVE_UP_MS);
    };
    const onClick = (e: MouseEvent) => {
      // mở tab mới, tải file, bấm kèm phím: trang hiện tại không chuyển
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      const a = e.target instanceof Element ? e.target.closest<HTMLAnchorElement>("a[href]") : null;
      if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
      const url = new URL(a.href, window.location.href);
      if (url.origin !== window.location.origin) return;
      // cùng trang (chỉ đổi #mục) thì không có gì để tải
      if (url.pathname === window.location.pathname && url.search === window.location.search) return;
      start();
    };
    document.addEventListener("click", onClick, true);
    window.addEventListener("popstate", start);
    return () => {
      document.removeEventListener("click", onClick, true);
      window.removeEventListener("popstate", start);
      window.clearTimeout(showTimer.current);
      window.clearTimeout(giveUpTimer.current);
    };
  }, []);

  // Đường dẫn đã đổi: trang mới đã vẽ. Chưa kịp hiện thì hủy luôn; đang hiện thì chạy nốt tới cuối
  // rồi mờ đi (setState trong timeout để không vẽ lại đồng bộ trong effect)
  useEffect(() => {
    window.clearTimeout(showTimer.current);
    window.clearTimeout(giveUpTimer.current);
    const t = window.setTimeout(() => setState((s) => (s === "loading" ? "done" : "idle")), 0);
    return () => window.clearTimeout(t);
  }, [pathname, search]);

  useEffect(() => {
    if (state !== "done") return;
    const t = window.setTimeout(() => setState("idle"), 500);
    return () => window.clearTimeout(t);
  }, [state]);

  return <div className="route-progress" data-state={state} aria-hidden="true" />;
}
