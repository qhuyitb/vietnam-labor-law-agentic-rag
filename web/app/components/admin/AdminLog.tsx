"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import { listAdminActions, type AdminActionFilters } from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { ADMIN_ACTION_LABELS, TARGET_TYPE_LABELS, labelOf } from "@/lib/labels.ts";

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { useLoad } from "../useLoad";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader } from "./ui";

type Filters = { target_type: string; page: number };

const DEFAULTS: Filters = { target_type: "", page: 1 };
const SPEC: Record<keyof Filters, FieldSpec> = {
  target_type: { kind: "enum", values: Object.keys(TARGET_TYPE_LABELS) },
  page: { kind: "int", min: 1 },
};

const fetchPage = (f: Filters) =>
  listAdminActions({
    target_type: f.target_type as AdminActionFilters["target_type"],
    page: f.page,
  });

// Nhật ký thao tác quản trị: ai khóa, mở khóa tài khoản nào, ngừng văn bản nào, xử lý câu nào, kể cả
// lệnh chạy trên máy. Giữ được lịch sử mà trạng thái hiện tại đã xóa (mở khóa xóa lý do khóa).
export function AdminLog() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const { data: page, error, busy } = useLoad(filters, fetchPage);

  function go(patch: Partial<Filters>) {
    const next = { ...filters, ...(patch.page ? {} : { page: 1 }), ...patch };
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  const items = page?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Nhật ký"
        description="Mọi thao tác quản trị, mới nhất trước, kể cả lệnh chạy trên máy chủ."
      />

      <div className="flex flex-wrap items-center gap-2">
        <FilterSelect
          label="Loại đối tượng"
          value={filters.target_type}
          options={[
            { value: "", label: "Mọi đối tượng" },
            ...Object.entries(TARGET_TYPE_LABELS).map(([value, label]) => ({ value, label })),
          ]}
          onChange={(target_type) => go({ target_type })}
        />
        {page && (
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {page.total.toLocaleString("vi-VN")} thao tác
          </span>
        )}
      </div>

      {error && <ErrorNote>Không tải được nhật ký: {error}</ErrorNote>}

      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Thời gian</TableHead>
              <TableHead>Người làm</TableHead>
              <TableHead>Thao tác</TableHead>
              <TableHead>Đối tượng</TableHead>
              <TableHead className="pr-4">Chi tiết</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((a) => (
              <TableRow key={a.id}>
                <TableCell className="pl-4 text-muted-foreground tabular-nums max-md:text-xs">
                  {formatDateTime(a.created_at)}
                </TableCell>
                <TableCell data-label="Người làm">
                  {a.admin_email ?? <span className="text-muted-foreground">lệnh trên máy</span>}
                </TableCell>
                <TableCell className="font-medium" data-label="Thao tác">
                  {labelOf(ADMIN_ACTION_LABELS, a.action)}
                </TableCell>
                <TableCell className="max-w-sm whitespace-normal" data-label="Đối tượng">
                  <div className="flex flex-col">
                    <span className="line-clamp-2">{a.target_label ?? a.target_id}</span>
                    <span className="text-xs text-muted-foreground">
                      {labelOf(TARGET_TYPE_LABELS, a.target_type)}
                    </span>
                  </div>
                </TableCell>
                <TableCell className="max-w-xs pr-4 whitespace-pre-wrap" data-label="Chi tiết">
                  {a.detail ?? <span className="text-muted-foreground">—</span>}
                </TableCell>
              </TableRow>
            ))}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                  Chưa có thao tác nào.
                </TableCell>
              </TableRow>
            )}
            {!page && !error && (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                  Đang tải…
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {page && <AdminPager page={page} busy={busy} onPage={(n) => go({ page: n })} />}
    </div>
  );
}
