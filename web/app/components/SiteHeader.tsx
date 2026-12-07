"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";

import { logout } from "@/lib/api.ts";
import type { User } from "@/lib/types.ts";

import { useAuth } from "./AuthProvider";
import { Avatar, ScaleIcon } from "./chat/icons";
import { ThemeToggle } from "./ThemeToggle";

export function SiteHeader() {
  const { user, loading, setUser } = useAuth();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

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
    <header className="site-header">
        {/* usePathname cần Suspense như menu bên dưới; lúc chờ vẫn hiện tên, chỉ chưa tô màu trang chủ */}
        <Suspense fallback={<Brand pathname="" />}>
          <CurrentBrand />
        </Suspense>
        {/* usePathname cần Suspense (trang động như /documents/[docId] chưa biết đường dẫn lúc build);
            trong lúc chờ vẫn hiện đủ menu, chỉ chưa đánh dấu trang đang xem */}
        <Suspense fallback={<MainNav pathname="" />}>
          <CurrentNav />
        </Suspense>
        <div className="account">
          <ThemeToggle />
          {loading ? null : user ? (
            // usePathname cần Suspense: lúc chờ vẫn hiện menu, chỉ chưa tô sáng khi đang ở /profile
            <Suspense fallback={<HeaderUserMenu user={user} onLogout={onLogout} leaving={leaving} />}>
              <CurrentUserMenu user={user} onLogout={onLogout} leaving={leaving} />
            </Suspense>
          ) : (
            <>
              {link("/login", "Đăng nhập")}
              {link("/register", "Đăng ký")}
            </>
          )}
        </div>
    </header>
  );
}

const NAV = [
  ["/chat", "Hỏi đáp"],
  ["/documents", "Tra cứu văn bản"],
  ["/feedback", "Góp ý"],
  ["/about", "Giới thiệu"],
] as const;

function CurrentBrand() {
  return <Brand pathname={usePathname()} />;
}

// Tên hệ thống: đang ở trang chủ thì tô xanh ngọc như mục menu đang xem
function Brand({ pathname }: { pathname: string }) {
  return (
    <Link href="/" className="brand" aria-current={pathname === "/" ? "page" : undefined}>
      <span className="brand-mark">
        <ScaleIcon />
      </span>
      Hỏi đáp pháp luật lao động
    </Link>
  );
}

function CurrentNav() {
  return <MainNav pathname={usePathname()} />;
}

// Trang đang xem: đúng đường dẫn, hoặc trang con của nó (/documents/xxx thuộc "Tra cứu văn bản")
// Trang quản trị là khu riêng (/admin, có trang đăng nhập riêng), không nằm trên thanh điều hướng
// công khai; quản trị viên vào bằng mục "Trang quản trị" trong menu tài khoản.
function MainNav({ pathname }: { pathname: string }) {
  return (
    <nav aria-label="Điều hướng chính">
      {NAV.map(([href, label]) => (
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

type UserMenuProps = { user: User; onLogout: () => void; leaving: boolean };

function CurrentUserMenu(props: UserMenuProps) {
  return <HeaderUserMenu {...props} current={usePathname() === "/profile"} />;
}

// Avatar + tên ở góc phải header, bấm thì xổ menu (giống chân thanh bên của trang hỏi đáp). Đang ở
// trang tài khoản (/profile) thì nút này sáng như mục menu đang xem
function HeaderUserMenu({ user, onLogout, leaving, current = false }: UserMenuProps & { current?: boolean }) {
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
        data-current={current || undefined}
      >
        <Avatar name={name} size={28} />
        <span className="user-chip-text">
          <span className="user-name">{name}</span>
        </span>
        <span className="chevron" aria-hidden="true" />
      </button>
      {open && (
        <div className="user-menu-pop" role="menu">
          <div className="menu-who">
            <strong>{name}</strong>
            <span>{user.email}</span>
          </div>
          <Link href="/profile" role="menuitem" onClick={() => setOpen(false)}>
            Thông tin cá nhân
          </Link>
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
