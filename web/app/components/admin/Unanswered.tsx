"use client";

import { CheckIcon, DownloadIcon, ExternalLinkIcon, RotateCcwIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import {
  errorMessage,
  escalationsCsvUrl,
  getEscalation,
  listEscalations,
  resolveEscalation,
  type EscalationFilters,
} from "@/lib/api.ts";
import { formatDateTime } from "@/lib/format.ts";
import { REASON_LABELS, REASON_TONES, TOOL_LABELS, reasonLabel } from "@/lib/labels.ts";
import type { Escalation, EscalationReason, EscalationSort } from "@/lib/types.ts";

import { Button, buttonVariants } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { useLoad } from "../useLoad";
import { useAdminCounts } from "./AdminShell";
import { Dialog } from "./Dialog";
import { Drawer } from "./Drawer";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader, ToneBadge } from "./ui";

type Status = "open" | "resolved";

type Filters = {
  status: Status;
  reason: string;
  sort: EscalationSort;
  page: number;
  // Dòng đang mở chi tiết (0: không mở)
  id: number;
};

const DEFAULTS: Filters = { status: "open", reason: "", sort: "last_seen", page: 1, id: 0 };
const REASONS: EscalationReason[] = ["missing_document", "retrieval_miss", "out_of_scope"];
const SPEC: Record<keyof Filters, FieldSpec> = {
  status: { kind: "enum", values: ["open", "resolved"] },
  reason: { kind: "enum", values: REASONS },
  sort: { kind: "enum", values: ["last_seen", "occurrences", "created"] },
  page: { kind: "int", min: 1 },
  id: { kind: "int", min: 1 },
};

const SORTS: { value: EscalationSort; label: string }[] = [
  { value: "last_seen", label: "Gặp gần nhất" },
  { value: "occurrences", label: "Gặp nhiều lần nhất" },
  { value: "created", label: "Ghi nhận mới nhất" },
];

// Ghi chú mẫu theo lý do: hành động thường làm với mỗi loại
const QUICK_NOTES: Record<string, string> = {
  missing_document: "Đã ghi nhận cần nạp văn bản",
  retrieval_miss: "Đã đưa vào danh sách soát truy xuất",
  out_of_scope: "Ngoài phạm vi, đóng",
};

// Bộ lọc gửi backend: mặc định (không chọn lý do) chỉ nhóm xử lý được, không lẫn câu ngoài phạm vi
function apiFilters(f: Filters): EscalationFilters {
  return {
    resolved: f.status === "resolved",
    reason: f.reason || undefined,
    actionable: f.reason === "" ? true : undefined,
    sort: f.sort,
    page: f.page,
  };
}

const fetchPage = (p: { f: Filters; round: number }) => listEscalations(apiFilters(p.f));
const fetchOne = (p: { id: number; round: number }) => getEscalation(p.id);

type Pending =
  | { kind: "one"; row: Escalation; resolve: boolean }
  | { kind: "bulk"; rows: Escalation[] }
  | null;

// Hộp thư "Câu chưa trả lời được" (bảng escalations): câu Agent không trả lời được vì thiếu văn bản,
// truy xuất trượt hoặc ngoài phạm vi. Bộ lọc, trang và dòng đang mở nằm trên URL.
export function Unanswered() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const [round, setRound] = useState(0);
  const { data: page, error: loadError, busy } = useLoad({ f: { ...filters, id: 0 }, round }, fetchPage);
  const { counts, refreshCounts } = useAdminCounts();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [pending, setPending] = useState<Pending>(null);

  function go(patch: Partial<Filters>) {
    // Đổi bộ lọc thì về trang 1 và bỏ chọn; mở/đóng chi tiết giữ nguyên trang
    const resetsPage = Object.keys(patch).some((k) => k !== "page" && k !== "id");
    const next = { ...filters, ...(resetsPage ? { page: 1 } : {}), ...patch };
    if (resetsPage || patch.page) setSelected(new Set());
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  function reload() {
    setRound((n) => n + 1);
    refreshCounts();
  }

  async function apply(rows: Escalation[], resolve: boolean, note: string) {
    let ok = 0;
    const failed: string[] = [];
    for (const row of rows) {
      try {
        await resolveEscalation(row.id, resolve, note);
        ok += 1;
      } catch (e) {
        failed.push(errorMessage(e));
      }
    }
    setPending(null);
    setSelected(new Set());
    reload();
    const verb = resolve ? "Đã xử lý" : "Đã mở lại";
    if (failed.length === 0) toast.success(rows.length > 1 ? `${verb} ${ok} câu` : `${verb} câu hỏi`);
    else toast.error(`${verb} ${ok} câu, lỗi ${failed.length} câu: ${failed[0]}`);
  }

  const items = page?.items ?? [];
  const selectable = filters.status === "open";
  const allChecked = items.length > 0 && items.every((r) => selected.has(r.id));
  const byReason = counts?.unanswered_by_reason ?? {};
  const openCount = (r: string) => (filters.status === "open" && counts ? ` (${byReason[r] ?? 0})` : "");
  const reasonOptions = [
    {
      value: "",
      label: `Cần xử lý: thiếu văn bản + truy xuất trượt${filters.status === "open" && counts ? ` (${counts.unanswered_open})` : ""}`,
    },
    ...REASONS.map((r) => ({ value: r, label: `${REASON_LABELS[r]}${openCount(r)}` })),
  ];
  const showMissing = filters.reason === "missing_document";
  const chosen = items.filter((r) => selected.has(r.id));

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Câu chưa trả lời được"
        description="Câu hỏi hệ thống không trả lời được. Xem các đoạn Agent đã tìm và công cụ đã gọi để biết thiếu gì, xử lý xong thì đánh dấu."
        actions={
          // Link tải thẳng (cookie phiên đi kèm vì cùng origin), giữ ngữ nghĩa link nên không dùng <Button>
          <a
            href={escalationsCsvUrl({ ...apiFilters(filters), page: undefined })}
            download
            className={buttonVariants({ variant: "outline", className: "max-md:h-10" })}
          >
            <DownloadIcon />
            Xuất CSV
          </a>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <Tabs value={filters.status} onValueChange={(v) => go({ status: v as Status })}>
          <TabsList>
            <TabsTrigger value="open" className="px-3">
              Đang chờ
            </TabsTrigger>
            <TabsTrigger value="resolved" className="px-3">
              Đã xử lý
            </TabsTrigger>
          </TabsList>
        </Tabs>
        <FilterSelect
          label="Lý do"
          value={filters.reason}
          options={reasonOptions}
          onChange={(reason) => go({ reason })}
          className="min-w-64"
        />
        <FilterSelect
          label="Sắp xếp"
          value={filters.sort}
          options={SORTS}
          onChange={(sort) => go({ sort: (sort || "last_seen") as EscalationSort })}
        />
        {page && (
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {page.total.toLocaleString("vi-VN")} câu
          </span>
        )}
      </div>

      {selectable && chosen.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-seal/40 bg-seal-soft/60 px-3 py-2 text-sm">
          <span className="font-medium">Đã chọn {chosen.length} câu</span>
          <Button size="sm" onClick={() => setPending({ kind: "bulk", rows: chosen })} className="max-md:h-9">
            <CheckIcon />
            Xử lý {chosen.length} câu đã chọn
          </Button>
          <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())} className="max-md:h-9">
            Bỏ chọn
          </Button>
        </div>
      )}

      {loadError && <ErrorNote>Không tải được danh sách: {loadError}</ErrorNote>}

      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              {selectable && (
                <TableHead className="w-10 pl-4">
                  <Checkbox
                    checked={allChecked}
                    onCheckedChange={(c) =>
                      setSelected(c ? new Set(items.map((r) => r.id)) : new Set())
                    }
                    aria-label="Chọn tất cả câu trong trang"
                  />
                </TableHead>
              )}
              <TableHead className={selectable ? undefined : "pl-4"}>Lý do</TableHead>
              <TableHead>Câu hỏi</TableHead>
              <TableHead className="text-right">Số lần</TableHead>
              <TableHead>Gặp gần nhất</TableHead>
              {showMissing && <TableHead>Văn bản còn thiếu</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((row) => (
              <TableRow key={row.id} data-state={selected.has(row.id) ? "selected" : undefined}>
                {selectable && (
                  <TableCell className="pl-4 max-md:absolute max-md:top-3 max-md:right-3">
                    <Checkbox
                      checked={selected.has(row.id)}
                      onCheckedChange={(c) =>
                        setSelected((s) => {
                          const n = new Set(s);
                          if (c) n.add(row.id);
                          else n.delete(row.id);
                          return n;
                        })
                      }
                      aria-label={`Chọn câu: ${row.question}`}
                      className="max-md:size-5"
                    />
                  </TableCell>
                )}
                <TableCell className={selectable ? "max-md:pr-8" : "pl-4"}>
                  <ToneBadge tone={REASON_TONES[row.reason as EscalationReason] ?? "unknown"}>
                    {reasonLabel(row.reason)}
                  </ToneBadge>
                </TableCell>
                <TableCell className="max-w-xl whitespace-normal">
                  <button
                    type="button"
                    className="line-clamp-2 text-left font-medium underline-offset-4 outline-hidden hover:underline focus-visible:ring-2 focus-visible:ring-ring max-md:min-h-10"
                    onClick={() => go({ id: row.id })}
                  >
                    {row.question}
                  </button>
                </TableCell>
                <TableCell className="text-right tabular-nums max-md:text-left" data-label="Số lần">
                  {row.occurrences}
                </TableCell>
                <TableCell className="text-muted-foreground tabular-nums" data-label="Gặp gần nhất">
                  {formatDateTime(row.last_seen_at ?? row.created_at)}
                </TableCell>
                {showMissing && (
                  <TableCell data-label="Còn thiếu">{row.missing_doc_ref ?? "—"}</TableCell>
                )}
              </TableRow>
            ))}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                  {filters.status === "open"
                    ? "Không còn câu nào đang chờ xử lý."
                    : "Chưa có câu nào được xử lý."}
                </TableCell>
              </TableRow>
            )}
            {!page && !loadError && (
              <TableRow>
                <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                  Đang tải…
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {page && <AdminPager page={page} busy={busy} onPage={(n) => go({ page: n })} />}

      <Drawer open={filters.id > 0} title="Chi tiết câu chưa trả lời được" onClose={() => go({ id: 0 })}>
        <Detail
          id={filters.id}
          round={round}
          onResolve={(row) => setPending({ kind: "one", row, resolve: true })}
          onReopen={(row) => setPending({ kind: "one", row, resolve: false })}
        />
      </Drawer>

      <Dialog
        open={pending !== null}
        title={
          pending?.kind === "bulk"
            ? `Xử lý ${pending.rows.length} câu đã chọn`
            : pending?.resolve === false
              ? "Mở lại câu hỏi"
              : "Đánh dấu đã xử lý"
        }
        description={
          pending?.kind === "one" && !pending.resolve
            ? "Câu hỏi quay lại danh sách đang chờ. Ghi chú lý do mở lại nếu có."
            : "Ghi chú việc đã làm (ví dụ đã nạp văn bản nào). Ghi chú lưu vào nhật ký quản trị."
        }
        confirmLabel={pending?.kind === "one" && !pending.resolve ? "Mở lại" : "Đánh dấu đã xử lý"}
        quickNotes={
          pending?.kind === "bulk"
            ? [...new Set(pending.rows.map((r) => QUICK_NOTES[r.reason]).filter(Boolean))]
            : pending?.kind === "one" && pending.resolve && QUICK_NOTES[pending.row.reason]
              ? [QUICK_NOTES[pending.row.reason]]
              : []
        }
        onClose={() => setPending(null)}
        onConfirm={(note) => {
          if (pending?.kind === "bulk") void apply(pending.rows, true, note);
          else if (pending?.kind === "one") void apply([pending.row], pending.resolve, note);
        }}
      />
    </div>
  );
}

const str = (v: unknown) => (typeof v === "string" ? v : v == null ? "" : JSON.stringify(v));

// Chi tiết một câu: nạp riêng theo id để mở được cả dòng nằm ngoài trang hoặc bộ lọc đang xem
function Detail({
  id,
  round,
  onResolve,
  onReopen,
}: {
  id: number;
  round: number;
  onResolve: (row: Escalation) => void;
  onReopen: (row: Escalation) => void;
}) {
  const { data: row, error, busy } = useLoad({ id, round }, fetchOne);
  if (error && !row) return <ErrorNote>Không tải được chi tiết: {error}</ErrorNote>;
  if (!row || (busy && row.id !== id)) return <p className="text-sm text-muted-foreground">Đang tải…</p>;

  return (
    <div className="flex flex-col gap-5 text-sm">
      <div className="flex flex-col gap-2">
        <ToneBadge tone={REASON_TONES[row.reason as EscalationReason] ?? "unknown"}>
          {reasonLabel(row.reason)}
        </ToneBadge>
        <p className="text-base leading-relaxed font-medium">{row.question}</p>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        <dt className="text-muted-foreground">Ghi nhận đầu tiên</dt>
        <dd className="tabular-nums">{formatDateTime(row.created_at)}</dd>
        <dt className="text-muted-foreground">Gặp gần nhất</dt>
        <dd className="tabular-nums">{formatDateTime(row.last_seen_at ?? row.created_at)}</dd>
        <dt className="text-muted-foreground">Số lần</dt>
        <dd className="tabular-nums">{row.occurrences}</dd>
        {row.missing_doc_ref && (
          <>
            <dt className="text-muted-foreground">Văn bản còn thiếu</dt>
            <dd>{row.missing_doc_ref}</dd>
          </>
        )}
        {row.resolved && (
          <>
            <dt className="text-muted-foreground">Đã xử lý lúc</dt>
            <dd className="tabular-nums">{row.resolved_at ? formatDateTime(row.resolved_at) : "chưa rõ"}</dd>
            <dt className="text-muted-foreground">Ghi chú</dt>
            <dd>{row.resolution_note ?? "—"}</dd>
          </>
        )}
      </dl>

      <div className="flex flex-wrap gap-2">
        {row.resolved ? (
          <Button variant="outline" onClick={() => onReopen(row)} className="max-md:h-10">
            <RotateCcwIcon />
            Mở lại
          </Button>
        ) : (
          <Button onClick={() => onResolve(row)} className="max-md:h-10">
            <CheckIcon />
            Đánh dấu đã xử lý
          </Button>
        )}
        {row.query_log_id !== null && (
          <Link
            href={`/admin/questions?id=${row.query_log_id}`}
            className={buttonVariants({ variant: "outline", className: "max-md:h-10" })}
          >
            <ExternalLinkIcon />
            Xem câu hỏi gốc
          </Link>
        )}
      </div>

      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Các đoạn Agent đã tìm (lần gần nhất)</h3>
        {row.retrieved_context.length === 0 ? (
          <p className="text-muted-foreground">Không tìm được đoạn nào.</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {row.retrieved_context.map((c, i) => (
              <li key={i} className="rounded-lg border bg-muted/40 p-3">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium">{str(c.citation) || str(c.passage_id)}</span>
                  {typeof c.score === "number" && (
                    <span className="text-xs text-muted-foreground tabular-nums">
                      điểm {c.score.toFixed(3)}
                    </span>
                  )}
                </div>
                {str(c.text) && (
                  <p className="mt-1.5 leading-relaxed whitespace-pre-wrap text-muted-foreground">
                    {str(c.text)}
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>

      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Công cụ Agent đã gọi</h3>
        {row.tool_trace.length === 0 ? (
          <p className="text-muted-foreground">Không gọi công cụ nào.</p>
        ) : (
          <ol className="flex flex-col gap-1.5">
            {row.tool_trace.map((t, i) => (
              <li key={i} className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
                <span className="font-medium">
                  {TOOL_LABELS[str(t.name)] ?? (str(t.name) || "công cụ")}
                </span>
                <code className="rounded bg-muted px-1.5 py-0.5 text-xs break-all">
                  {str(t.args ?? t.arguments)}
                </code>
                {typeof t.passages === "number" && (
                  <span className="text-xs text-muted-foreground">{t.passages} đoạn</span>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
