"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Suspense,
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

import { getAdminCounts, logout } from "@/lib/api.ts";
import { ADMIN_SECTIONS, type AdminSectionHref } from "@/lib/labels.ts";
import type { AdminCounts, User } from "@/lib/types.ts";

import { useAuth } from "../AuthProvider";
import {
  ArrowLeftIcon,
  Avatar,
  ChatIcon,
  CloseIcon,
  FileIcon,
  GridIcon,
  InboxIcon,
  ListIcon,
  LogoutIcon,
  MenuIcon,
  ScaleIcon,
  ServerIcon,
  StarIcon,
  UsersIcon,
} from "../chat/icons";
import { ThemeToggle } from "../ThemeToggle";
import { useLoad } from "../useLoad";

interface AdminCountsState {
  // null khi chưa tải xong hoặc tải lỗi
  counts: AdminCounts | null;
  // Gọi sau khi xử lý một mục (đóng câu chưa trả lời được, xử lý đánh giá) để số trên sidebar khớp
  refreshCounts: () => void;
}

export const AdminCountsContext = createContext<AdminCountsState | null>(null);

export function useAdminCounts(): AdminCountsState {
  const state = useContext(AdminCountsContext);
  if (!state) throw new Error("useAdminCounts phải nằm trong AdminShell");
  return state;
}

const ICONS: Record<AdminSectionHref, () => ReactNode> = {
  "/admin": GridIcon,
  "/admin/questions": ChatIcon,
  "/admin/unanswered": InboxIcon,
  "/admin/feedback": StarIcon,
  "/admin/documents": FileIcon,
  "/admin/users": UsersIcon,
  "/admin/audit": ListIcon,
  "/admin/system": ServerIcon,
};

// Số việc còn mở hiện cạnh tên mục; "đang mở" không tính câu ngoài phạm vi (backend đã loại)
function badgeOf(href: AdminSectionHref, counts: AdminCounts | null): number {
  if (!counts) return 0;
  if (href === "/admin/unanswered") return counts.unanswered_open;
  if (href === "/admin/feedback") return counts.feedback_new_down + counts.site_feedback_new;
  return 0;
}

// `fetcher` của useLoad phải cố định: hàm cấp module; lượt tải (tham số của useLoad) đổi là tải lại
const loadCounts = () => getAdminCounts();

// Khung trang quản trị: sidebar các mục (ngăn kéo trên mobile), chặn theo vai trò, số đếm việc còn
// mở dùng chung cho các mục. Chặn ở giao diện chỉ để khỏi hiện trang trống; quyền thật do backend kiểm
// (`require_admin` trả 401/403 cho mọi API /admin).
export function AdminShell({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div className="adm-gate">
        <p className="muted">Đang tải…</p>
      </div>
    );
  }
  if (!user) {
    return (
      <Gate title="Cần đăng nhập">
        <p>Trang quản trị chỉ dành cho quản trị viên.</p>
        <Link href="/login" className="button">
          Đăng nhập
        </Link>
      </Gate>
    );
  }
  if (user.role !== "admin") {
    return (
      <Gate title="Không có quyền quản trị">
        <p>
          Tài khoản {user.email} không có quyền quản trị. Quản trị viên được cấp bằng lệnh{" "}
          <code>make create-admin</code> trên máy chủ.
        </p>
        <Link href="/hoi-dap" className="button secondary">
          Về trang hỏi đáp
        </Link>
      </Gate>
    );
  }
  return <Shell user={user}>{children}</Shell>;
}

function Gate({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="adm-gate">
      <div className="adm-gate-card">
        <span className="adm-brand-mark">
          <ScaleIcon />
        </span>
        <h1>{title}</h1>
        {children}
      </div>
    </div>
  );
}

function Shell({ user, children }: { user: User; children: ReactNode }) {
  const { setUser } = useAuth();
  const router = useRouter();
  const [round, setRound] = useState(0);
  const { data: counts } = useLoad(round, loadCounts);
  // Ngăn kéo sidebar trên mobile
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);

  async function onLogout() {
    setLeaving(true);
    try {
      await logout();
    } catch {
      // backend lỗi: vẫn coi như đã đăng xuất ở giao diện
    }
    setUser(null);
    router.push("/");
  }

  const name = user.display_name || user.email;
  const close = () => setOpen(false);

  return (
    <AdminCountsContext.Provider
      value={{ counts, refreshCounts: () => setRound((n) => n + 1) }}
    >
      <div className="adm-root">
        <aside
          id="adm-sidebar"
          className={open ? "adm-sidebar open" : "adm-sidebar"}
          aria-label="Thanh bên quản trị"
        >
          <div className="adm-brand">
            <span className="adm-brand-mark">
              <ScaleIcon />
            </span>
            <span className="adm-brand-text">
              <strong>Quản trị</strong>
              <span>Hỏi đáp pháp luật lao động</span>
            </span>
            <button
              type="button"
              className="icon-button adm-drawer-close"
              onClick={close}
              aria-label="Đóng menu"
            >
              <CloseIcon />
            </button>
          </div>
          {/* usePathname cần Suspense (cacheComponents); trong lúc chờ vẫn hiện đủ mục, chưa đánh dấu mục đang xem */}
          <Suspense fallback={<SectionNav pathname="" counts={counts} onNavigate={close} />}>
            <CurrentSectionNav counts={counts} onNavigate={close} />
          </Suspense>
          <div className="adm-sidebar-foot">
            <Link href="/hoi-dap" className="adm-nav-link adm-back" onClick={close}>
              <ArrowLeftIcon />
              <span>Về trang hỏi đáp</span>
            </Link>
            <div className="adm-account">
              <Avatar name={name} size={32} />
              <span className="adm-account-text" title={user.email}>
                <strong>{name}</strong>
                <span>{user.email}</span>
              </span>
              <ThemeToggle />
              <button
                type="button"
                className="icon-button adm-logout"
                onClick={onLogout}
                disabled={leaving}
                aria-label="Đăng xuất"
                title="Đăng xuất"
              >
                <LogoutIcon />
              </button>
            </div>
          </div>
        </aside>
        {open && <div className="adm-scrim" onClick={close} aria-hidden="true" />}
        <div className="adm-main">
          <header className="adm-topbar">
            <button
              type="button"
              className="icon-button"
              onClick={() => setOpen(true)}
              aria-label="Mở menu quản trị"
              aria-controls="adm-sidebar"
              aria-expanded={open}
            >
              <MenuIcon />
            </button>
            <span className="adm-brand-mark small">
              <ScaleIcon />
            </span>
            <strong>Quản trị</strong>
          </header>
          <main className="adm-content">{children}</main>
        </div>
      </div>
    </AdminCountsContext.Provider>
  );
}

function CurrentSectionNav(props: { counts: AdminCounts | null; onNavigate: () => void }) {
  return <SectionNav pathname={usePathname()} {...props} />;
}

function SectionNav({
  pathname,
  counts,
  onNavigate,
}: {
  pathname: string;
  counts: AdminCounts | null;
  onNavigate: () => void;
}) {
  return (
    <nav className="adm-nav" aria-label="Mục quản trị">
      {ADMIN_SECTIONS.map(({ href, label }) => {
        // Tổng quan chỉ sáng ở đúng /admin; các mục khác sáng cả ở trang con
        const current = href === "/admin" ? pathname === href : pathname.startsWith(href);
        const badge = badgeOf(href, counts);
        const Icon = ICONS[href];
        return (
          <Link
            key={href}
            href={href}
            className="adm-nav-link"
            aria-current={current ? "page" : undefined}
            onClick={onNavigate}
          >
            <Icon />
            <span>{label}</span>
            {badge > 0 && (
              <span className="adm-nav-badge" aria-label={`${badge} việc cần xử lý`}>
                {badge > 99 ? "99+" : badge}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
