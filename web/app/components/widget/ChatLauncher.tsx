"use client";

import { X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Mascot } from "./Mascot";
import { useWidget } from "./WidgetProvider";
import styles from "./widget.module.css";

// Cửa sổ chat chỉ tải khi bấm mở lần đầu: trang tra cứu văn bản không phải tải thêm code chat
const ChatWidget = dynamic(() => import("./ChatWidget"), { ssr: false });

const GREETED_KEY = "lawrag.widgetGreeted";
const GREET_DELAY_MS = 3000;
const GREET_SHOW_MS = 8000;
// Trang không hiện nút: đăng nhập, đăng ký (đang làm việc khác). /chat và /admin không thuộc layout này
const HIDDEN = /^\/(?:login|register)(?:\/|$)/;

function greetedThisSession(): boolean {
  try {
    return window.sessionStorage.getItem(GREETED_KEY) === "1";
  } catch {
    return true;
  }
}

function markGreeted(): void {
  try {
    window.sessionStorage.setItem(GREETED_KEY, "1");
  } catch {
    // storage bị chặn: coi như đã chào
  }
}

// Nút chatbot ở góc phải dưới (#160): lắc và chào một lần mỗi phiên trình duyệt, chấm đỏ khi có câu trả
// lời mới lúc cửa sổ đóng, bấm để mở hoặc đóng cửa sổ chat.
export function ChatLauncher() {
  const pathname = usePathname();
  const { open, setOpen, unread } = useWidget();
  const reduceMotion = useReducedMotion();
  const [loaded, setLoaded] = useState(false);
  const [greeting, setGreeting] = useState(false);
  const [wiggle, setWiggle] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(open);
  const hidden = HIDDEN.test(pathname);

  // Lời chào: ~3 giây sau khi vào trang, một lần mỗi phiên; trang chủ đã có ô hỏi nhanh nên không chào
  useEffect(() => {
    if (hidden || open || pathname === "/" || greetedThisSession()) return;
    const start = setTimeout(() => {
      markGreeted();
      setGreeting(true);
      setWiggle(true);
    }, GREET_DELAY_MS);
    return () => clearTimeout(start);
  }, [hidden, open, pathname]);

  // Bong bóng tự ẩn sau 8 giây hoặc khi người dùng cuộn trang
  useEffect(() => {
    if (!greeting) return;
    const hide = () => setGreeting(false);
    const timer = setTimeout(hide, GREET_SHOW_MS);
    window.addEventListener("scroll", hide, { passive: true, once: true });
    return () => {
      clearTimeout(timer);
      window.removeEventListener("scroll", hide);
    };
  }, [greeting]);

  // Đóng cửa sổ thì trả focus về nút
  useEffect(() => {
    if (wasOpen.current && !open) button.current?.focus();
    wasOpen.current = open;
  }, [open]);

  if (hidden) return null;

  function toggle() {
    setGreeting(false);
    if (!open) setLoaded(true);
    setOpen(!open);
  }

  return (
    <>
      {loaded && <ChatWidget />}
      <div className={styles.dock} data-chat-widget="">
        <AnimatePresence>
          {greeting && !open && (
            <motion.div
              className={styles.greeting}
              initial={reduceMotion ? { opacity: 0 } : { opacity: 0, x: 8, scale: 0.96 }}
              animate={reduceMotion ? { opacity: 1 } : { opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.2 }}
            >
              {/* Không dùng aria-live: trình đọc màn hình không phải đọc lời chào ở mỗi trang */}
              <button type="button" className={styles.greetingText} onClick={toggle}>
                Xin chào! Tôi giúp gì được cho bạn về luật lao động?
              </button>
              <button
                type="button"
                className={styles.greetingClose}
                onClick={() => setGreeting(false)}
                aria-label="Đóng lời chào"
              >
                <X size={14} aria-hidden="true" />
              </button>
            </motion.div>
          )}
        </AnimatePresence>
        <button
          ref={button}
          type="button"
          className={styles.launcher}
          data-wiggle={wiggle ? "" : undefined}
          data-open={open ? "" : undefined}
          onAnimationEnd={() => setWiggle(false)}
          onClick={toggle}
          aria-label={open ? "Đóng trợ lý hỏi đáp" : "Mở trợ lý hỏi đáp"}
          aria-expanded={open}
        >
          {open ? <X size={26} aria-hidden="true" /> : <Mascot size={38} />}
          {unread && !open && <span className={styles.unread} aria-label="Có câu trả lời mới" />}
        </button>
      </div>
    </>
  );
}
