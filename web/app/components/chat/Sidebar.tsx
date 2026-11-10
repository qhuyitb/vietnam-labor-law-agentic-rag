"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";

import type { HistoryGroup } from "@/lib/history.ts";
import { roleLabel } from "@/lib/labels.ts";
import type { ConversationSummary, User } from "@/lib/types.ts";

import { ThemeToggle } from "../ThemeToggle";
import { Avatar, CheckIcon, CloseIcon, PencilIcon, PlusIcon, TrashIcon } from "./icons";

interface Props {
  user: User | null;
  groups: HistoryGroup[];
  activeId: string | null;
  busy: boolean;
  opening: string | null;
  error: string | null;
  open: boolean;
  onClose: () => void;
  onNew: () => void;
  onOpen: (id: string) => void;
  onRename: (c: ConversationSummary, title: string) => Promise<boolean>;
  onDelete: (c: ConversationSummary) => void;
  onProfile: () => void;
  onLogout: () => void;
}

// Thanh bên trái: tạo hội thoại mới, lịch sử theo nhóm thời gian (US08), tài khoản ở chân (US03, US04)
export function Sidebar(props: Props) {
  const { user, groups, activeId, busy, opening, error, open, onClose } = props;
  return (
    <aside className={open ? "sidebar open" : "sidebar"} aria-label="Lịch sử hội thoại">
      <div className="sidebar-top">
        <Link href="/" className="brand" onClick={onClose}>
          Pháp luật lao động
        </Link>
        <button type="button" className="icon-button only-mobile" onClick={onClose} aria-label="Đóng">
          <CloseIcon />
        </button>
      </div>
      <button type="button" className="new-chat" onClick={props.onNew} disabled={busy}>
        <PlusIcon /> Cuộc trò chuyện mới
      </button>
      <nav className="sidebar-links" aria-label="Cổng thông tin">
        <Link href="/">Trang chủ</Link>
        <Link href="/van-ban">Tra cứu văn bản</Link>
        <Link href="/gop-y">Góp ý</Link>
        <ThemeToggle label />
      </nav>

      <nav className="history">
        {!user && (
          <p className="muted small history-note">
            Bạn đang dùng với tư cách khách, hội thoại không được lưu.{" "}
            <Link href="/login">Đăng nhập</Link> để xem lại lịch sử.
          </p>
        )}
        {error && <p className="error small">{error}</p>}
        {user && groups.length === 0 && !error && (
          <p className="muted small history-note">Chưa có cuộc trò chuyện nào.</p>
        )}
        {groups.map((g) => (
          <section key={g.label}>
            <h3 className="history-label">{g.label}</h3>
            <ul className="conversation-list">
              {g.items.map((c) => (
                <HistoryItem
                  key={c.id}
                  c={c}
                  active={c.id === activeId}
                  disabled={busy || opening !== null}
                  opening={opening === c.id}
                  onOpen={props.onOpen}
                  onRename={props.onRename}
                  onDelete={props.onDelete}
                />
              ))}
            </ul>
          </section>
        ))}
      </nav>

      <div className="sidebar-footer">
        {user ? (
          <UserMenu user={user} onProfile={props.onProfile} onLogout={props.onLogout} />
        ) : (
          <div className="guest-actions">
            <Link href="/login" className="button">
              Đăng nhập
            </Link>
            <Link href="/register" className="button secondary">
              Đăng ký
            </Link>
          </div>
        )}
      </div>
    </aside>
  );
}

function HistoryItem({
  c,
  active,
  disabled,
  opening,
  onOpen,
  onRename,
  onDelete,
}: {
  c: ConversationSummary;
  active: boolean;
  disabled: boolean;
  opening: boolean;
  onOpen: (id: string) => void;
  onRename: (c: ConversationSummary, title: string) => Promise<boolean>;
  onDelete: (c: ConversationSummary) => void;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save(e: FormEvent) {
    e.preventDefault();
    const title = (draft ?? "").trim();
    if (!title || title === c.title) return setDraft(null);
    setSaving(true);
    const ok = await onRename(c, title);
    setSaving(false);
    if (ok) setDraft(null);
  }

  if (draft !== null) {
    return (
      <li className="active editing">
        <form className="rename-form" onSubmit={save}>
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => e.key === "Escape" && setDraft(null)}
            maxLength={80}
            aria-label="Tên mới của cuộc trò chuyện"
            autoFocus
            disabled={saving}
          />
          <button type="submit" className="icon-button" aria-label="Lưu tên" disabled={saving}>
            <CheckIcon />
          </button>
          <button
            type="button"
            className="icon-button"
            aria-label="Hủy đổi tên"
            onClick={() => setDraft(null)}
          >
            <CloseIcon />
          </button>
        </form>
      </li>
    );
  }

  return (
    <li className={active ? "active" : undefined}>
      <button
        type="button"
        className="conversation-open"
        onClick={() => onOpen(c.id)}
        disabled={disabled}
        title={c.title}
        aria-current={active ? "page" : undefined}
      >
        <span className="conversation-title">{opening ? "Đang mở…" : c.title}</span>
      </button>
      <span className="item-actions">
        <button
          type="button"
          className="icon-button"
          onClick={() => setDraft(c.title)}
          aria-label={`Sửa tên ${c.title}`}
          title="Sửa tên"
        >
          <PencilIcon />
        </button>
        <button
          type="button"
          className="icon-button danger"
          onClick={() => onDelete(c)}
          disabled={disabled}
          aria-label={`Xóa ${c.title}`}
          title="Xóa"
        >
          <TrashIcon />
        </button>
      </span>
    </li>
  );
}

// Chân thanh bên: avatar + tên, bấm thì menu xổ lên
function UserMenu({
  user,
  onProfile,
  onLogout,
}: {
  user: User;
  onProfile: () => void;
  onLogout: () => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!box.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const choose = (action: () => void) => () => {
    setOpen(false);
    action();
  };

  return (
    <div className="user-menu" ref={box}>
      {open && (
        <div className="user-menu-pop" role="menu">
          <button type="button" role="menuitem" onClick={choose(onProfile)}>
            Thông tin cá nhân &amp; Đổi mật khẩu
          </button>
          {user.role === "admin" && (
            <Link href="/admin" role="menuitem" onClick={() => setOpen(false)}>
              Trang quản trị
            </Link>
          )}
          <button type="button" role="menuitem" className="danger-text" onClick={choose(onLogout)}>
            Đăng xuất
          </button>
        </div>
      )}
      <button
        type="button"
        className="user-chip"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
      >
        <Avatar name={user.display_name || user.email} />
        <span className="user-chip-text">
          <span className="user-name">{user.display_name || user.email}</span>
          <span className="muted small">{roleLabel(user.role)}</span>
        </span>
      </button>
    </div>
  );
}
