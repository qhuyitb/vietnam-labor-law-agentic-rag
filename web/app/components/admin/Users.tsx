"use client";

import { LockIcon, LockOpenIcon, SearchIcon } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import { errorMessage, listUsers, lockUser, unlockUser, type UserFilters } from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { roleLabel } from "@/lib/labels.ts";
import type { AdminUser } from "@/lib/types.ts";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { useAuth } from "../AuthProvider";
import { useLoad } from "../useLoad";
import { Dialog } from "./Dialog";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader, ToneBadge } from "./ui";

type Filters = { q: string; status: string; role: string; page: number };

const DEFAULTS: Filters = { q: "", status: "", role: "", page: 1 };
const SPEC: Record<keyof Filters, FieldSpec> = {
  q: { kind: "string" },
  status: { kind: "enum", values: ["active", "locked"] },
  role: { kind: "enum", values: ["user", "admin"] },
  page: { kind: "int", min: 1 },
};

const fetchPage = (p: { f: Filters; round: number }) =>
  listUsers({
    q: p.f.q || undefined,
    status: (p.f.status || "all") as UserFilters["status"],
    role: p.f.role || undefined,
    page: p.f.page,
  });

type Pending = { user: AdminUser; lock: boolean } | null;

// AD03: danh sách tài khoản, khóa và mở khóa. Không khóa được chính mình hay quản trị viên khác
// (backend trả 400; nút tắt sẵn). Khóa bắt buộc ghi lý do qua hộp thoại.
export function Users() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const [round, setRound] = useState(0);
  const { data: page, error, busy } = useLoad({ f: filters, round }, fetchPage);
  const { user: self } = useAuth();
  const [pending, setPending] = useState<Pending>(null);
  const [draft, setDraft] = useState(filters.q);

  function go(patch: Partial<Filters>) {
    const next = { ...filters, ...(patch.page ? {} : { page: 1 }), ...patch };
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  function search(e: FormEvent) {
    e.preventDefault();
    go({ q: draft.trim() });
  }

  async function confirm(note: string) {
    if (!pending) return;
    const { user, lock } = pending;
    setPending(null);
    try {
      if (lock) await lockUser(user.id, note);
      else await unlockUser(user.id);
      toast.success(lock ? `Đã khóa ${user.email}` : `Đã mở khóa ${user.email}`);
      setRound((n) => n + 1);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const items = page?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Người dùng"
        description="Tài khoản đã đăng ký. Khóa tài khoản đăng xuất người đó khỏi mọi thiết bị; quản trị viên được cấp bằng lệnh trên máy chủ."
      />

      <div className="flex flex-wrap items-center gap-2">
        <form onSubmit={search} role="search" className="relative min-w-60 flex-1">
          <SearchIcon
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Tìm theo email hoặc tên, bấm Enter"
            aria-label="Tìm người dùng"
            className="pl-8 max-md:h-10"
          />
        </form>
        <FilterSelect
          label="Trạng thái"
          value={filters.status}
          options={[
            { value: "", label: "Mọi trạng thái" },
            { value: "active", label: "Đang hoạt động" },
            { value: "locked", label: "Đang bị khóa" },
          ]}
          onChange={(status) => go({ status })}
        />
        <FilterSelect
          label="Vai trò"
          value={filters.role}
          options={[
            { value: "", label: "Mọi vai trò" },
            { value: "user", label: roleLabel("user") },
            { value: "admin", label: roleLabel("admin") },
          ]}
          onChange={(role) => go({ role })}
        />
        {page && (
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {page.total.toLocaleString("vi-VN")} tài khoản
          </span>
        )}
      </div>

      {error && <ErrorNote>Không tải được danh sách tài khoản: {error}</ErrorNote>}

      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Tài khoản</TableHead>
              <TableHead>Vai trò</TableHead>
              <TableHead>Trạng thái</TableHead>
              <TableHead className="text-right" title="Số hội thoại trong lịch sử của tài khoản">
                Hội thoại
              </TableHead>
              <TableHead>Đăng nhập gần nhất</TableHead>
              <TableHead>Tạo lúc</TableHead>
              <TableHead className="pr-4 text-right">
                <span className="sr-only">Thao tác</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((u) => {
              const protectedRow = u.id === self?.id || u.role === "admin";
              return (
                <TableRow key={u.id}>
                  <TableCell className="pl-4 whitespace-normal">
                    <div className="font-medium">{u.display_name}</div>
                    <div className="text-xs text-muted-foreground">{u.email}</div>
                  </TableCell>
                  <TableCell data-label="Vai trò">{roleLabel(u.role)}</TableCell>
                  <TableCell className="whitespace-normal" data-label="Trạng thái">
                    <div className="flex flex-col gap-1">
                      {u.is_active ? (
                        <ToneBadge tone="ok">Hoạt động</ToneBadge>
                      ) : (
                        <>
                          <ToneBadge tone="bad">Đã khóa</ToneBadge>
                          {u.locked_at && (
                            <span className="text-xs text-muted-foreground tabular-nums">
                              {formatDateTime(u.locked_at)}
                            </span>
                          )}
                          {u.lock_reason && <span className="text-xs">{u.lock_reason}</span>}
                        </>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="text-right tabular-nums max-md:text-left" data-label="Hội thoại">
                    {u.conversations.toLocaleString("vi-VN")}
                  </TableCell>
                  <TableCell className="text-muted-foreground tabular-nums" data-label="Đăng nhập">
                    {u.last_login_at ? formatDateTime(u.last_login_at) : "chưa"}
                  </TableCell>
                  <TableCell className="text-muted-foreground tabular-nums" data-label="Tạo lúc">
                    {formatDateTime(u.created_at)}
                  </TableCell>
                  <TableCell className="pr-4 text-right max-md:pt-2">
                    {u.is_active ? (
                      <Button
                        variant="outline"
                        size="sm"
                        className="text-destructive hover:text-destructive max-md:h-10"
                        disabled={protectedRow}
                        title={protectedRow ? "Không khóa được chính mình hoặc quản trị viên" : undefined}
                        onClick={() => setPending({ user: u, lock: true })}
                      >
                        <LockIcon />
                        Khóa
                      </Button>
                    ) : (
                      <Button
                        variant="outline"
                        size="sm"
                        className="max-md:h-10"
                        onClick={() => setPending({ user: u, lock: false })}
                      >
                        <LockOpenIcon />
                        Mở khóa
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">
                  Không có tài khoản nào khớp.
                </TableCell>
              </TableRow>
            )}
            {!page && !error && (
              <TableRow>
                <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">
                  Đang tải…
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {page && <AdminPager page={page} busy={busy} onPage={(n) => go({ page: n })} />}

      <Dialog
        open={pending !== null}
        title={pending?.lock ? `Khóa tài khoản ${pending.user.email}` : `Mở khóa ${pending?.user.email ?? ""}`}
        description={
          pending?.lock
            ? "Người này bị đăng xuất khỏi mọi thiết bị và không đăng nhập được cho tới khi mở khóa. Lý do lưu vào nhật ký."
            : "Người này đăng nhập lại được ngay. Ghi chú lưu vào nhật ký."
        }
        confirmLabel={pending?.lock ? "Khóa tài khoản" : "Mở khóa"}
        danger={pending?.lock}
        reasonRequired={pending?.lock}
        onClose={() => setPending(null)}
        onConfirm={(note) => void confirm(note)}
      />
    </div>
  );
}
