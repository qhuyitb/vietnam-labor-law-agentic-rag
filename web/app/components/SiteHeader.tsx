"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { logout } from "@/lib/api.ts";
import { roleLabel } from "@/lib/labels.ts";
import type { User } from "@/lib/types.ts";

import { useAuth } from "./AuthProvider";
import { Avatar, ScaleIcon } from "./chat/icons";
import { ProfileModal } from "./chat/ProfileModal";
import { ThemeToggle } from "./ThemeToggle";

export function SiteHeader() {
  const { user, loading, setUser } = useAuth();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);

  async function onLogout() {
    setLeaving(true);
    try {
      await logout();
    } catch {
      // backend lỗi: vẫn coi như đã đăng xuất ở giao diện
    }
    setUser(null);
    setLeaving(false);
    router.push("/");
  }

  const link = (href: string, label: string) => <Link href={href}>{label}</Link>;

  return (
    <>
      <header className="site-header">
        <Link href="/" className="brand">
          <span className="brand-mark">
            <ScaleIcon />
          </span>
          Hỏi đáp pháp luật lao động
        </Link>
        {/* usePathname cần Suspense (trang động như /van-ban/[docId] chưa biết đường dẫn lúc build);
            trong lúc chờ vẫn hiện đủ menu, chỉ chưa đánh dấu trang đang xem */}
        <Suspense fallback={<MainNav pathname="" admin={user?.role === "admin"} />}>
          <CurrentNav admin={user?.role === "admin"} />
        </Suspense>
        <div className="account">
          <ThemeToggle />
          {loading ? null : user ? (
            <HeaderUserMenu
              user={user}
              onLogout={onLogout}
              onProfile={() => setProfileOpen(true)}
              leaving={leaving}
            />
          ) : (
            <>
              {link("/login", "Đăng nhập")}
              {link("/register", "Đăng ký")}
            </>
          )}
        </div>
      </header>
      {/* Cửa sổ hồ sơ (US04) vẽ ngoài <header>: header là sticky có z-index riêng và kiểu chữ riêng */}
      {profileOpen && user && <ProfileModal user={user} onClose={() => setProfileOpen(false)} />}
    </>
  );
}

const NAV = [
  ["/hoi-dap", "Hỏi đáp"],
  ["/van-ban", "Tra cứu văn bản"],
  ["/gop-y", "Góp ý"],
  ["/gioi-thieu", "Giới thiệu"],
] as const;

function CurrentNav({ admin }: { admin: boolean }) {
  return <MainNav pathname={usePathname()} admin={admin} />;
}

// Trang đang xem: đúng đường dẫn, hoặc trang con của nó (/van-ban/xxx thuộc "Tra cứu văn bản")
function MainNav({ pathname, admin }: { pathname: string; admin: boolean }) {
  const items = admin ? [...NAV, ["/admin", "Quản trị"] as const] : NAV;
  return (
    <nav aria-label="Điều hướng chính">
      {items.map(([href, label]) => (
        <Link
          key={href}
          href={href}
          aria-current={pathname === href || pathname.startsWith(`${href}/`) ? "page" : undefined}
        >
          {label}
        </Link>
      ))}
    </nav>
  );
}

// Avatar + tên ở góc phải header, bấm thì xổ menu (giống chân thanh bên của trang hỏi đáp)
function HeaderUserMenu({
  user,
  onLogout,
  onProfile,
  leaving,
}: {
  user: User;
  onLogout: () => void;
  onProfile: () => void;
  leaving: boolean;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const name = user.display_name || user.email;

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

  return (
    <div className="user-menu header-user" ref={box}>
      <button
        type="button"
        className="header-user-btn"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        title={user.email}
      >
        <Avatar name={name} size={34} />
        <span className="user-chip-text">
          <span className="user-name">{name}</span>
          <span className="small">{roleLabel(user.role)}</span>
        </span>
        <span className="chevron" aria-hidden="true" />
      </button>
      {open && (
        <div className="user-menu-pop" role="menu">
          <div className="menu-who">
            <strong>{name}</strong>
            <span>{user.email}</span>
          </div>
          {/* Mở cửa sổ hồ sơ tại chỗ, không rời trang (đang hỏi đáp dở cũng không mất); trang /profile vẫn có */}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              onProfile();
            }}
          >
            Thông tin cá nhân &amp; Đổi mật khẩu
          </button>
          {user.role === "admin" && (
            <Link href="/admin" role="menuitem" onClick={() => setOpen(false)}>
              Trang quản trị
            </Link>
          )}
          <button
            type="button"
            role="menuitem"
            className="danger-text"
            onClick={() => {
              setOpen(false);
              onLogout();
            }}
            disabled={leaving}
          >
            Đăng xuất
          </button>
        </div>
      )}
    </div>
  );
}
