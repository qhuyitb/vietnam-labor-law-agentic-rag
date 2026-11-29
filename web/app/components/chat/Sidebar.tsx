"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import type { HistoryGroup } from "@/lib/history.ts";
import type { ConversationSummary, User } from "@/lib/types.ts";
import { GUEST_HANDOFF_NOTE, GUEST_NOTE } from "@/lib/privacy.ts";

import { CheckIcon, CloseIcon, PencilIcon, PlusIcon, TrashIcon } from "./icons";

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
}

// Thanh bên trái: tạo hội thoại mới và lịch sử theo nhóm thời gian (US08). Điều hướng, chế độ sáng/tối
// và tài khoản nằm ở header chung phía trên, như mọi trang khác (review #133).
export function Sidebar(props: Props) {
  const { user, groups, activeId, busy, opening, error, open, onClose } = props;
  return (
    <aside className={open ? "sidebar open" : "sidebar"} aria-label="Lịch sử hội thoại">
      <div className="sidebar-top only-mobile">
        <span className="muted small">Lịch sử hội thoại</span>
        <button type="button" className="icon-button" onClick={onClose} aria-label="Đóng">
          <CloseIcon />
        </button>
      </div>
      <button type="button" className="new-chat" onClick={props.onNew} disabled={busy}>
        <PlusIcon /> Cuộc trò chuyện mới
      </button>

      <nav className="history">
        {!user && (
          <p className="muted small history-note">
            {GUEST_NOTE} {GUEST_HANDOFF_NOTE} <Link href="/login?next=/chat">Đăng nhập</Link>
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
