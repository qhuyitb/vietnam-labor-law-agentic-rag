"use client";

import {
  ArrowLeftIcon,
  ChevronsUpDownIcon,
  FileTextIcon,
  InboxIcon,
  LayoutDashboardIcon,
  LogOutIcon,
  MessagesSquareIcon,
  ScaleIcon,
  ScrollTextIcon,
  ServerIcon,
  StarIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Suspense,
  createContext,
  useContext,
  useEffect,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from "react";

import { getAdminCounts, logout } from "@/lib/api.ts";
import { ADMIN_SECTIONS, type AdminSectionHref } from "@/lib/labels.ts";
import type { AdminCounts, User } from "@/lib/types.ts";

import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { buttonVariants } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Separator } from "@/components/ui/separator";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";

import { useAuth } from "../AuthProvider";
import { useLoad } from "../useLoad";
import { ThemeMenuItem } from "./AdminThemeToggle";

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

const ICONS: Record<AdminSectionHref, LucideIcon> = {
  "/admin": LayoutDashboardIcon,
  "/admin/questions": MessagesSquareIcon,
  "/admin/unanswered": InboxIcon,
  "/admin/feedback": StarIcon,
  "/admin/documents": FileTextIcon,
  "/admin/users": UsersIcon,
  "/admin/audit": ScrollTextIcon,
  "/admin/system": ServerIcon,
};

// Số việc còn mở hiện cạnh tên mục; "đang mở" không tính câu ngoài phạm vi (backend đã loại)
function badgeOf(href: AdminSectionHref, counts: AdminCounts | null): number {
  if (!counts) return 0;
  if (href === "/admin/unanswered") return counts.unanswered_open;
  if (href === "/admin/feedback") return counts.feedback_new_down + counts.site_feedback_new;
  return 0;
}

// Mục đang xem: Tổng quan chỉ ở đúng /admin, các mục khác gồm cả trang con
function isCurrent(href: string, pathname: string): boolean {
  return href === "/admin" ? pathname === href : pathname.startsWith(href);
}

// `fetcher` của useLoad phải cố định: hàm cấp module; lượt tải (tham số của useLoad) đổi là tải lại
const loadCounts = () => getAdminCounts();

// Màn hình rộng (≥ 1280px) mở đủ sidebar, hẹp hơn (768–1279px) thu thành cột icon để nội dung đủ chỗ. Dưới 768px
// sidebar của shadcn tự chuyển thành ngăn kéo (Sheet).
const WIDE_QUERY = "(min-width: 1280px)";
function subscribeWide(onChange: () => void): () => void {
  const media = window.matchMedia(WIDE_QUERY);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}
function useWide(): boolean {
  return useSyncExternalStore(
    subscribeWide,
    () => window.matchMedia(WIDE_QUERY).matches,
    () => true,
  );
}

// Khung trang quản trị: sidebar các mục, chặn theo vai trò, số đếm việc còn mở dùng chung cho các
// mục. Chặn ở giao diện chỉ để khỏi hiện trang trống; quyền thật do backend kiểm (`require_admin` trả
// 401/403 cho mọi API /admin).
export function AdminShell({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <Gate>
        <p className="text-sm text-muted-foreground">Đang tải…</p>
      </Gate>
    );
  }
  if (!user) {
    // Chưa đăng nhập: sang trang đăng nhập riêng của khu quản trị, đăng nhập xong quay lại đúng trang
    return (
      <Gate>
        <p className="text-sm text-muted-foreground">Đang chuyển tới trang đăng nhập…</p>
        <Suspense>
          <LoginRedirect />
        </Suspense>
      </Gate>
    );
  }
  if (user.role !== "admin") {
    return (
      <Gate title="Không có quyền quản trị">
        <p className="text-sm text-muted-foreground">
          Tài khoản {user.email} không có quyền quản trị. Quản trị viên được cấp bằng lệnh{" "}
          <code className="rounded bg-muted px-1 py-0.5 text-xs">make create-admin</code> trên máy chủ.
        </p>
        <Link href="/hoi-dap" className={buttonVariants({ variant: "outline", size: "lg", className: "mt-2 w-full" })}>
          Về trang hỏi đáp
        </Link>
      </Gate>
    );
  }
  return <Shell user={user}>{children}</Shell>;
}

function LoginRedirect() {
  const router = useRouter();
  const pathname = usePathname();
  const query = useSearchParams().toString();
  useEffect(() => {
    const next = pathname + (query ? `?${query}` : "");
    router.replace(`/admin/login?next=${encodeURIComponent(next)}`);
  }, [router, pathname, query]);
  return null;
}

// Màn hình chờ / chặn: thẻ giữa trang trên nền giấy
export function Gate({ title, children }: { title?: string; children: ReactNode }) {
  return (
    <div className="flex min-h-svh items-center justify-center bg-background p-4">
      <div className="w-full max-w-sm rounded-xl border bg-card p-6 shadow-sm">
        <BrandMark className="mb-4" />
        {title && <h1 className="mb-2 text-lg font-semibold">{title}</h1>}
        <div className="flex flex-col gap-2">{children}</div>
      </div>
    </div>
  );
}

// Dấu cán cân: biểu tượng của khu quản trị
function BrandMark({ className = "" }: { className?: string }) {
  return (
    <span
      className={`flex size-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground ${className}`}
      aria-hidden="true"
    >
      <ScaleIcon className="size-5" />
    </span>
  );
}

function Shell({ user, children }: { user: User; children: ReactNode }) {
  const [round, setRound] = useState(0);
  const { data: counts } = useLoad(round, loadCounts);
  const wide = useWide();
  // Người dùng tự mở/thu sidebar: giữ lựa chọn cho tới khi độ rộng màn hình đổi nhóm (rộng ↔ hẹp)
  const [choice, setChoice] = useState<{ wide: boolean; open: boolean } | null>(null);
  const open = choice && choice.wide === wide ? choice.open : wide;

  return (
    <AdminCountsContext.Provider
      value={{ counts, refreshCounts: () => setRound((n) => n + 1) }}
    >
      <TooltipProvider>
        <SidebarProvider open={open} onOpenChange={(o) => setChoice({ wide, open: o })}>
          <Sidebar collapsible="icon" aria-label="Thanh bên quản trị">
            <SidebarHeader>
              <Link
                href="/admin"
                className="flex items-center gap-2.5 rounded-md p-1 outline-hidden focus-visible:ring-2 focus-visible:ring-sidebar-ring group-data-[collapsible=icon]:p-0"
              >
                <span
                  className="flex size-8 shrink-0 items-center justify-center rounded-md bg-sidebar-primary text-sidebar-primary-foreground"
                  aria-hidden="true"
                >
                  <ScaleIcon className="size-4.5" />
                </span>
                <span className="grid leading-tight group-data-[collapsible=icon]:hidden">
                  <span className="font-semibold">Quản trị</span>
                  <span className="truncate text-xs text-sidebar-foreground/70">
                    Hỏi đáp pháp luật lao động
                  </span>
                </span>
              </Link>
            </SidebarHeader>
            <SidebarContent>
              <SidebarGroup>
                <SidebarGroupContent>
                  {/* usePathname cần Suspense (cacheComponents); lúc chờ vẫn hiện đủ mục, chưa đánh dấu mục đang xem */}
                  <Suspense fallback={<SectionNav pathname="" counts={counts} />}>
                    <CurrentSectionNav counts={counts} />
                  </Suspense>
                </SidebarGroupContent>
              </SidebarGroup>
            </SidebarContent>
            <SidebarFooter>
              <SidebarMenu>
                <SidebarMenuItem>
                  <SidebarMenuButton
                    render={<Link href="/hoi-dap" />}
                    tooltip="Về trang hỏi đáp"
                    className="text-sidebar-foreground/80"
                  >
                    <ArrowLeftIcon />
                    <span>Về trang hỏi đáp</span>
                  </SidebarMenuButton>
                </SidebarMenuItem>
                <SidebarMenuItem>
                  <AccountMenu user={user} />
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarFooter>
            <SidebarRail />
          </Sidebar>
          <SidebarInset className="min-w-0">
            <header className="sticky top-0 z-10 flex h-12 shrink-0 items-center gap-2 border-b bg-background/90 px-3 backdrop-blur supports-[backdrop-filter]:bg-background/75 md:px-4">
              <SidebarTrigger
                className="-ml-1 max-md:size-10"
                aria-label="Mở hoặc thu gọn thanh bên"
              />
              <Separator orientation="vertical" className="mr-1 h-4! self-center!" />
              <Suspense fallback={<span className="text-sm font-medium">Quản trị</span>}>
                <CurrentSectionTitle />
              </Suspense>
            </header>
            <div className="mx-auto w-full max-w-7xl flex-1 px-4 py-5 md:px-6 md:py-6">
              {/* Đổi mục thì nội dung mới hiện lên; usePathname cần Suspense, lúc chờ vẽ thẳng không hiệu ứng */}
              <Suspense fallback={children}>
                <SectionFade>{children}</SectionFade>
              </Suspense>
            </div>
          </SidebarInset>
        </SidebarProvider>
        <Toaster position="top-right" />
      </TooltipProvider>
    </AdminCountsContext.Provider>
  );
}

function SectionFade({ children }: { children: ReactNode }) {
  return (
    <div key={usePathname()} className="rise-in">
      {children}
    </div>
  );
}

function CurrentSectionTitle() {
  const pathname = usePathname();
  const section = ADMIN_SECTIONS.find((s) => isCurrent(s.href, pathname));
  return <span className="truncate text-sm font-medium">{section?.label ?? "Quản trị"}</span>;
}

function CurrentSectionNav({ counts }: { counts: AdminCounts | null }) {
  return <SectionNav pathname={usePathname()} counts={counts} />;
}

function SectionNav({ pathname, counts }: { pathname: string; counts: AdminCounts | null }) {
  // Bấm một mục trên mobile thì đóng ngăn kéo
  const { isMobile, setOpenMobile } = useSidebar();
  return (
    <SidebarMenu aria-label="Mục quản trị">
      {ADMIN_SECTIONS.map(({ href, label }) => {
        const badge = badgeOf(href, counts);
        const Icon = ICONS[href];
        const current = isCurrent(href, pathname);
        return (
          <SidebarMenuItem key={href}>
            <SidebarMenuButton
              render={
                <Link
                  href={href}
                  aria-current={current ? "page" : undefined}
                  onClick={() => isMobile && setOpenMobile(false)}
                />
              }
              isActive={current}
              tooltip={badge > 0 ? `${label} (${badge})` : label}
              className="h-9 max-md:h-11"
            >
              <Icon />
              <span>{label}</span>
            </SidebarMenuButton>
            {badge > 0 && (
              // Sidebar thu thành icon thì badge số bị ẩn: hiện chấm dấu son trên icon thay thế
              <span
                className="pointer-events-none absolute top-1 right-1 hidden size-2 rounded-full bg-seal ring-2 ring-sidebar group-data-[collapsible=icon]:block"
                aria-hidden="true"
              />
            )}
            {badge > 0 && (
              <SidebarMenuBadge
                className="top-2! bg-seal text-white peer-data-active/menu-button:text-white max-md:top-3!"
                aria-label={`${badge} việc cần xử lý`}
              >
                {badge > 99 ? "99+" : badge}
              </SidebarMenuBadge>
            )}
          </SidebarMenuItem>
        );
      })}
    </SidebarMenu>
  );
}

function initials(name: string): string {
  const parts = name.replace(/@.*/, "").split(/[\s._-]+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts.at(-1)![0] : (parts[0] ?? "?").slice(0, 2)).toUpperCase();
}

function AccountMenu({ user }: { user: User }) {
  const { setUser } = useAuth();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);
  const name = user.display_name || user.email;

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

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <SidebarMenuButton
            size="lg"
            className="data-popup-open:bg-sidebar-accent"
            aria-label={`Tài khoản ${name}`}
          />
        }
      >
        <Avatar className="size-8 rounded-md">
          <AvatarFallback className="rounded-md bg-sidebar-accent text-xs text-sidebar-accent-foreground">
            {initials(name)}
          </AvatarFallback>
        </Avatar>
        <span className="grid flex-1 text-left leading-tight">
          <span className="truncate text-sm font-medium">{name}</span>
          <span className="truncate text-xs text-sidebar-foreground/70">{user.email}</span>
        </span>
        <ChevronsUpDownIcon className="ml-auto" />
      </DropdownMenuTrigger>
      <DropdownMenuContent side="top" align="start" className="min-w-56">
        <DropdownMenuGroup>
          <DropdownMenuLabel className="font-normal">
            <span className="block truncate font-medium text-foreground">{name}</span>
            <span className="block truncate text-xs text-muted-foreground">{user.email}</span>
          </DropdownMenuLabel>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <ThemeMenuItem />
        <DropdownMenuItem variant="destructive" onClick={onLogout} disabled={leaving}>
          <LogOutIcon />
          Đăng xuất
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
