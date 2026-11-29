"use client";

import { CheckIcon, ExternalLinkIcon, RotateCcwIcon, ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import {
  errorMessage,
  getFeedbackStats,
  listAnswerFeedback,
  listSiteFeedback,
  setFeedbackStatus,
  type AnswerFeedbackFilters,
  type SiteFeedbackFilters,
} from "@/lib/api.ts";
import { pct } from "@/lib/chart.ts";
import { formatDateTime } from "@/lib/format.ts";
import { FEEDBACK_REASON_LABELS, SITE_FEEDBACK_KIND_LABELS, labelOf } from "@/lib/labels.ts";
import type { FeedbackStatus } from "@/lib/types.ts";

import { Button, buttonVariants } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { useLoad } from "../useLoad";
import { useAdminCounts } from "./AdminShell";
import { StatBand, StatCard } from "./StatCard";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader, ToneBadge } from "./ui";

type Filters = {
  view: string;
  rating: string;
  reason: string;
  kind: string;
  status: string;
  page: number;
};

const DEFAULTS: Filters = { view: "answers", rating: "", reason: "", kind: "", status: "", page: 1 };
const SPEC: Record<keyof Filters, FieldSpec> = {
  view: { kind: "enum", values: ["answers", "site"] },
  rating: { kind: "enum", values: ["up", "down"] },
  reason: { kind: "enum", values: Object.keys(FEEDBACK_REASON_LABELS) },
  kind: { kind: "enum", values: Object.keys(SITE_FEEDBACK_KIND_LABELS) },
  status: { kind: "enum", values: ["new", "resolved"] },
  page: { kind: "int", min: 1 },
};

const STATUS_OPTIONS = [
  { value: "", label: "Mọi trạng thái" },
  { value: "new", label: "Chưa xem" },
  { value: "resolved", label: "Đã xử lý" },
];

const loadAnswers = (p: { f: Filters; round: number }) =>
  listAnswerFeedback({
    rating: p.f.rating as AnswerFeedbackFilters["rating"],
    reason: p.f.reason as AnswerFeedbackFilters["reason"],
    status: (p.f.status || "all") as AnswerFeedbackFilters["status"],
    page: p.f.page,
  });
const loadSite = (p: { f: Filters; round: number }) =>
  listSiteFeedback({
    kind: p.f.kind as SiteFeedbackFilters["kind"],
    status: (p.f.status || "all") as SiteFeedbackFilters["status"],
    page: p.f.page,
  });

const fmt = (n: number) => n.toLocaleString("vi-VN");

// Đánh giá câu trả lời ("Hữu ích"/"Chưa tốt") và góp ý chung của người dùng. Mỗi đánh giá dẫn sang
// mục Câu hỏi để xem câu trả lời và trích dẫn người dùng đã thấy. Bộ lọc nằm trên URL.
export function Feedback() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const [round, setRound] = useState(0);
  const { data: stats, error: statsError } = useLoad(round, getFeedbackStats);
  const { refreshCounts } = useAdminCounts();

  function go(patch: Partial<Filters>) {
    const next = { ...filters, ...(patch.page ? {} : { page: 1 }), ...patch };
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  async function toggle(kind: "answers" | "site", id: number, status: FeedbackStatus) {
    const next = status === "new" ? "resolved" : "new";
    try {
      await setFeedbackStatus(kind, id, next);
      toast.success(next === "resolved" ? "Đã đánh dấu đã xử lý" : "Đã mở lại");
      setRound((n) => n + 1);
      refreshCounts();
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const downReasons = stats ? Object.entries(stats.down_reasons).sort((a, b) => b[1] - a[1]) : [];
  const maxReason = Math.max(1, ...downReasons.map(([, n]) => n));

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Đánh giá & góp ý"
        description="Người dùng bấm Hữu ích hoặc Chưa tốt dưới câu trả lời, hoặc gửi góp ý chung."
      />

      {statsError && <ErrorNote>Không tải được thống kê: {statsError}</ErrorNote>}

      <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
        <StatBand label="Tổng hợp đánh giá" busy={!stats} cols="grid-cols-3">
          <StatCard label="Lượt đánh giá" value={stats ? fmt(stats.answers_total) : "—"} />
          <StatCard
            label="Hữu ích"
            value={stats ? pct(stats.answers_up, stats.answers_total) : "—"}
            hint={stats ? `${fmt(stats.answers_up)} lượt` : undefined}
          />
          <StatCard
            label="Chưa tốt"
            value={stats ? pct(stats.answers_down, stats.answers_total) : "—"}
            hint={stats ? `${fmt(stats.answers_down)} lượt` : undefined}
          />
        </StatBand>
        <div className="rounded-xl border bg-card p-4">
          <h2 className="text-sm font-medium">Lý do “Chưa tốt”</h2>
          {downReasons.length === 0 ? (
            <p className="mt-2 text-sm text-muted-foreground">Chưa có lượt Chưa tốt nào.</p>
          ) : (
            <ul className="mt-2 flex flex-col gap-1.5">
              {downReasons.map(([code, n]) => (
                <li key={code}>
                  <button
                    type="button"
                    onClick={() => go({ view: "answers", rating: "down", reason: code })}
                    className="grid w-full grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 rounded-md p-1 text-left text-sm outline-hidden hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span className="truncate">{labelOf(FEEDBACK_REASON_LABELS, code)}</span>
                    <span className="font-medium tabular-nums">{fmt(n)}</span>
                    <span className="col-span-2 h-1.5 overflow-hidden rounded-full bg-muted">
                      <span className="block h-full rounded-full bg-chart-4" style={{ width: `${(n / maxReason) * 100}%` }} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Tabs
          value={filters.view}
          onValueChange={(v) => go({ view: String(v), rating: "", reason: "", kind: "" })}
          className="max-md:w-full"
        >
          <TabsList className="max-md:w-full">
            <TabsTrigger value="answers" className="gap-1.5 px-3">
              Đánh giá câu trả lời
              {stats && <NewCount n={stats.answers_new} />}
            </TabsTrigger>
            <TabsTrigger value="site" className="gap-1.5 px-3">
              Góp ý chung
              {stats && <NewCount n={stats.site_new} />}
            </TabsTrigger>
          </TabsList>
        </Tabs>
        {filters.view === "answers" ? (
          <>
            <FilterSelect
              label="Đánh giá"
              value={filters.rating}
              options={[
                { value: "", label: "Hữu ích và Chưa tốt" },
                { value: "down", label: "Chưa tốt" },
                { value: "up", label: "Hữu ích" },
              ]}
              onChange={(rating) => go({ rating })}
            />
            <FilterSelect
              label="Lý do"
              value={filters.reason}
              options={[
                { value: "", label: "Mọi lý do" },
                ...Object.entries(FEEDBACK_REASON_LABELS).map(([value, label]) => ({ value, label })),
              ]}
              onChange={(reason) => go({ reason })}
            />
          </>
        ) : (
          <FilterSelect
            label="Loại góp ý"
            value={filters.kind}
            options={[
              { value: "", label: "Mọi loại" },
              ...Object.entries(SITE_FEEDBACK_KIND_LABELS).map(([value, label]) => ({ value, label })),
            ]}
            onChange={(kind) => go({ kind })}
          />
        )}
        <FilterSelect
          label="Trạng thái"
          value={filters.status}
          options={STATUS_OPTIONS}
          onChange={(status) => go({ status })}
        />
      </div>

      {filters.view === "answers" ? (
        <AnswerList filters={filters} round={round} onPage={(page) => go({ page })} onToggle={toggle} />
      ) : (
        <SiteList filters={filters} round={round} onPage={(page) => go({ page })} onToggle={toggle} />
      )}
    </div>
  );
}

// Số mục chưa xem cạnh tên tab
function NewCount({ n }: { n: number }) {
  if (n === 0) return null;
  return (
    <span className="rounded-full bg-seal px-1.5 text-xs leading-5 font-medium text-white tabular-nums">
      {fmt(n)}
      <span className="sr-only"> chưa xem</span>
    </span>
  );
}

type ListProps = {
  filters: Filters;
  round: number;
  onPage: (page: number) => void;
  onToggle: (kind: "answers" | "site", id: number, status: FeedbackStatus) => void;
};

function StatusButton({ status, onClick }: { status: FeedbackStatus; onClick: () => void }) {
  return status === "new" ? (
    <Button size="sm" variant="outline" onClick={onClick} className="max-md:h-10">
      <CheckIcon />
      Đánh dấu đã xử lý
    </Button>
  ) : (
    <Button size="sm" variant="ghost" onClick={onClick} className="text-muted-foreground max-md:h-10">
      <RotateCcwIcon />
      Mở lại
    </Button>
  );
}

function AnswerList({ filters, round, onPage, onToggle }: ListProps) {
  const { data: page, error, busy } = useLoad({ f: filters, round }, loadAnswers);
  const items = page?.items ?? [];
  return (
    <>
      {error && <ErrorNote>Không tải được đánh giá: {error}</ErrorNote>}
      {!page && !error && <p className="text-sm text-muted-foreground">Đang tải…</p>}
      {page && items.length === 0 && (
        <p className="rounded-xl border bg-card py-10 text-center text-sm text-muted-foreground">
          Không có đánh giá nào khớp.
        </p>
      )}
      <ul className="stagger flex flex-col gap-2" aria-busy={busy}>
        {items.map((item) => (
          <li
            key={item.id}
            className={`flex flex-col gap-2 rounded-xl border bg-card p-4 text-sm ${
              item.status === "new" && item.rating === "down" ? "border-l-4 border-l-seal" : ""
            }`}
          >
            <div className="flex flex-wrap items-center gap-2">
              {item.rating === "up" ? (
                <ToneBadge tone="ok">
                  <ThumbsUpIcon className="size-3" aria-hidden="true" />
                  Hữu ích
                </ToneBadge>
              ) : (
                <ToneBadge tone="bad">
                  <ThumbsDownIcon className="size-3" aria-hidden="true" />
                  Chưa tốt
                </ToneBadge>
              )}
              {item.reasons.map((r) => (
                <ToneBadge key={r} tone="warn">
                  {labelOf(FEEDBACK_REASON_LABELS, r)}
                </ToneBadge>
              ))}
              {item.status === "resolved" && <ToneBadge tone="unknown">Đã xử lý</ToneBadge>}
              <span className="text-xs text-muted-foreground tabular-nums">
                {formatDateTime(item.updated_at)}, {item.user_email ?? "khách"}
              </span>
            </div>
            <p className="leading-relaxed">
              <span className="text-muted-foreground">Câu hỏi: </span>
              <span className="font-medium">{item.question}</span>
            </p>
            {item.comment && (
              <blockquote className="border-l-2 pl-3 text-muted-foreground italic">{item.comment}</blockquote>
            )}
            <div className="flex flex-wrap gap-2">
              <Link
                href={`/admin/questions?id=${item.answer_id}`}
                className={buttonVariants({ size: "sm", variant: "outline", className: "max-md:h-10" })}
              >
                <ExternalLinkIcon />
                Xem câu hỏi và câu trả lời
              </Link>
              <StatusButton status={item.status} onClick={() => onToggle("answers", item.id, item.status)} />
            </div>
          </li>
        ))}
      </ul>
      {page && <AdminPager page={page} busy={busy} onPage={onPage} />}
    </>
  );
}

function SiteList({ filters, round, onPage, onToggle }: ListProps) {
  const { data: page, error, busy } = useLoad({ f: filters, round }, loadSite);
  const items = page?.items ?? [];
  return (
    <>
      {error && <ErrorNote>Không tải được góp ý: {error}</ErrorNote>}
      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Thời gian</TableHead>
              <TableHead>Loại</TableHead>
              <TableHead>Nội dung</TableHead>
              <TableHead>Người gửi</TableHead>
              <TableHead className="pr-4 text-right">
                <span className="sr-only">Thao tác</span>
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((f) => (
              <TableRow key={f.id} className={f.status === "resolved" ? "text-muted-foreground" : undefined}>
                <TableCell className="pl-4 text-muted-foreground tabular-nums max-md:text-xs">
                  {formatDateTime(f.created_at)}
                </TableCell>
                <TableCell data-label="Loại">{labelOf(SITE_FEEDBACK_KIND_LABELS, f.kind)}</TableCell>
                <TableCell className="max-w-lg whitespace-pre-wrap">{f.content}</TableCell>
                <TableCell className="whitespace-normal" data-label="Người gửi">
                  {f.email ?? <span className="text-muted-foreground">khách, không để email</span>}
                  {f.from_account && <span className="block text-xs text-muted-foreground">tài khoản</span>}
                </TableCell>
                <TableCell className="pr-4 text-right max-md:pt-2">
                  <StatusButton status={f.status} onClick={() => onToggle("site", f.id, f.status)} />
                </TableCell>
              </TableRow>
            ))}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                  Không có góp ý nào khớp.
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
      {page && <AdminPager page={page} busy={busy} onPage={onPage} />}
    </>
  );
}
