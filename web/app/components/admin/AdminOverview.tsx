"use client";

import { CheckCircle2Icon, ChevronRightIcon, RefreshCwIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import { getAdminStats, getReady } from "@/lib/api.ts";
import { delta, formatMs, pct, pointDelta } from "@/lib/chart.ts";
import {
  ADMIN_OUTCOME_LABELS,
  OUTCOME_COLORS,
  OUTCOME_KEYS,
  RATING_COLORS,
  RATING_LABELS,
  REASON_COLORS,
  REASON_LABELS,
} from "@/lib/labels.ts";
import type { EscalationReason, Ready } from "@/lib/types.ts";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

import { useLoad } from "../useLoad";
import { useAdminCounts } from "./AdminShell";
import { LineDayChart, StackedDayChart, type DaySeries } from "./charts/DayCharts";
import { StatBand, StatCard, type Delta } from "./StatCard";

type Days = 7 | 30;

const DEFAULTS: { days: Days } = { days: 7 };
const SPEC: Record<"days", FieldSpec> = { days: { kind: "enum", values: ["7", "30"] } };

// `fetcher` của useLoad phải cố định: hàm cấp module; `round` tăng là tải lại
const loadStats = ({ days }: { days: Days; round: number }) => getAdminStats(days);
const loadReady = () => getReady();

// Tên ngắn của dịch vụ trong /ready (chi tiết ở mục Hệ thống)
const SERVICE_NAMES: Record<string, string> = {
  postgres: "PostgreSQL",
  qdrant: "Qdrant",
  llm: "LLM",
  reranker: "Reranker",
  redis: "Redis",
};

const REASONS: EscalationReason[] = ["missing_document", "retrieval_miss", "out_of_scope"];

const OUTCOME_SERIES: DaySeries[] = OUTCOME_KEYS.map((key) => ({
  key,
  label: ADMIN_OUTCOME_LABELS[key],
  color: OUTCOME_COLORS[key],
}));

const RATING_SERIES: DaySeries[] = (["up", "down"] as const).map((key) => ({
  key,
  label: RATING_LABELS[key],
  color: RATING_COLORS[key],
}));

const LATENCY_SERIES: DaySeries[] = [
  { key: "p50_ms", label: "p50", color: "var(--primary)" },
  { key: "p95_ms", label: "p95", color: "var(--seal)" },
];

// Mức đổi của số có thể vắng (phân vị khi kỳ không có câu nào)
const deltaOf = (cur: number | null, prev: number | null): Delta =>
  cur === null || prev === null ? { text: "—", dir: "flat" } : delta(cur, prev);

// Trang Tổng quan: dải số liệu so với kỳ trước, biểu đồ theo ngày, việc cần xử lý, dịch vụ. Đọc
// `?days=` nên trang (app/(admin)/admin/page.tsx) phải bọc trong Suspense.
export function AdminOverview() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  // `?days=999` hay giá trị lạ rơi về 7 ngày
  const { days } = readFilters(params, DEFAULTS, SPEC);
  const [round, setRound] = useState(0);
  const { data: stats, error, busy } = useLoad({ days, round }, loadStats);
  const { data: ready, error: readyError } = useLoad(round, loadReady);
  const { counts, refreshCounts } = useAdminCounts();

  function reload() {
    setRound((n) => n + 1);
    refreshCounts();
  }

  function setDays(d: Days) {
    router.replace(pathname + writeFilters({ days: d }, DEFAULTS), { scroll: false });
  }

  const cur = stats?.current;
  const prev = stats?.previous;
  const note = `so với ${days} ngày trước`;
  const byDay = stats?.by_day ?? [];
  const noQuestions = !cur || cur.questions === 0;
  const waiting = stats ? null : "Đang tải…";

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Tổng quan</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Hoạt động hỏi đáp {days} ngày gần nhất theo giờ Việt Nam, so với {days} ngày trước đó.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <ToggleGroup
            variant="outline"
            spacing={0}
            value={[String(days)]}
            onValueChange={(v: string[]) => v[0] && setDays(Number(v[0]) as Days)}
            aria-label="Khoảng thời gian"
          >
            {([7, 30] as const).map((d) => (
              <ToggleGroupItem
                key={d}
                value={String(d)}
                className="px-3 data-pressed:bg-primary data-pressed:text-primary-foreground max-md:h-10"
              >
                {d} ngày
              </ToggleGroupItem>
            ))}
          </ToggleGroup>
          <Button variant="outline" onClick={reload} disabled={busy} className="max-md:h-10">
            <RefreshCwIcon className={busy ? "animate-spin" : undefined} />
            {busy ? "Đang tải…" : "Tải lại"}
          </Button>
        </div>
      </div>

      <ServiceStrip ready={ready} error={readyError} />
      {error && (
        <p role="alert" className="rounded-lg bg-bad-soft px-3 py-2 text-sm text-bad">
          Không tải được thống kê: {error}
        </p>
      )}

      <StatBand label="Chỉ số chính" busy={busy}>
        <StatCard
          label="Câu hỏi"
          value={cur ? String(cur.questions) : "—"}
          hint={cur && cur.error > 0 ? `${cur.error} lượt lỗi` : undefined}
          delta={cur && prev ? delta(cur.questions, prev.questions) : undefined}
          deltaNote={note}
          better="none"
        />
        <StatCard
          label="Trả lời được"
          value={cur ? pct(cur.answered, cur.questions) : "—"}
          hint={cur && cur.questions > 0 ? `${cur.answered} câu` : undefined}
          delta={
            cur && prev
              ? pointDelta(cur.answered, cur.questions, prev.answered, prev.questions)
              : undefined
          }
          deltaNote={note}
        />
        <StatCard
          label="Không có căn cứ"
          value={cur ? pct(cur.no_basis, cur.questions) : "—"}
          hint={cur && cur.questions > 0 ? `${cur.no_basis} câu` : undefined}
          delta={
            cur && prev
              ? pointDelta(cur.no_basis, cur.questions, prev.no_basis, prev.questions)
              : undefined
          }
          deltaNote={note}
          better="down"
        />
        <StatCard
          label="Hữu ích"
          value={cur ? pct(cur.up, cur.up + cur.down) : "—"}
          hint={
            cur && cur.up + cur.down > 0
              ? `${cur.up} hữu ích, ${cur.down} chưa tốt`
              : "Chưa có đánh giá"
          }
          delta={
            cur && prev ? pointDelta(cur.up, cur.up + cur.down, prev.up, prev.up + prev.down) : undefined
          }
          deltaNote={note}
        />
        <StatCard
          label="Thời gian trả lời p95"
          value={cur ? formatMs(cur.p95_ms) : "—"}
          hint={cur && cur.p50_ms !== null ? `p50 ${formatMs(cur.p50_ms)}` : undefined}
          delta={cur && prev ? deltaOf(cur.p95_ms, prev.p95_ms) : undefined}
          deltaNote={note}
          better="down"
        />
        <StatCard
          label="Câu chưa trả lời được"
          value={counts ? String(counts.unanswered_open) : "—"}
          hint="Đang mở, không tính ngoài phạm vi"
          href="/admin/unanswered"
        />
      </StatBand>

      <div className="stagger grid gap-5 lg:grid-cols-3">
        <Panel
          title="Kết quả theo ngày"
          description="Số câu hỏi mỗi ngày theo kết quả. Bấm một cột để xem các câu của ngày đó."
          className="lg:col-span-2"
        >
          <StackedDayChart
            label={`Số câu hỏi mỗi ngày trong ${days} ngày, tách theo kết quả`}
            rows={byDay.map((d) => ({ ...d }))}
            series={OUTCOME_SERIES}
            empty={noQuestions}
            emptyText={waiting ?? "Chưa có câu hỏi"}
            onDayClick={(day) => router.push(`/admin/questions?date_from=${day}&date_to=${day}`)}
          />
        </Panel>

        <Docket ready={ready} />

        <Panel title="Thời gian trả lời" description="p50 và p95 mỗi ngày">
          <LineDayChart
            label={`Thời gian trả lời p50 và p95 mỗi ngày trong ${days} ngày`}
            rows={byDay.map((d) => ({ ...d }))}
            series={LATENCY_SERIES}
            empty={noQuestions}
            emptyText={waiting ?? "Chưa có câu hỏi"}
            format={formatMs}
          />
        </Panel>

        <Panel title="Đánh giá theo ngày" description="Lượt bấm Hữu ích và Chưa tốt mỗi ngày">
          <StackedDayChart
            label={`Số lượt đánh giá Hữu ích và Chưa tốt mỗi ngày trong ${days} ngày`}
            rows={byDay.map((d) => ({ ...d }))}
            series={RATING_SERIES}
            empty={!cur || cur.up + cur.down === 0}
            emptyText={waiting ?? "Chưa có đánh giá"}
            height={220}
          />
        </Panel>

        <Panel title="Câu chưa trả lời được" description="Đang mở, theo lý do">
          <ReasonBars counts={counts?.unanswered_by_reason ?? null} />
        </Panel>
      </div>
    </div>
  );
}

function Panel({
  title,
  description,
  className = "",
  children,
}: {
  title: string;
  description?: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Card className={`min-w-0 ${className}`}>
      <CardHeader>
        <CardTitle>
          <h2>{title}</h2>
        </CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}

// Thanh ngang theo lý do; bấm một dòng sang hộp thư đã lọc theo lý do đó
function ReasonBars({ counts }: { counts: Record<string, number> | null }) {
  if (!counts) return <p className="text-sm text-muted-foreground">Đang tải…</p>;
  const max = Math.max(1, ...REASONS.map((r) => counts[r] ?? 0));
  return (
    <ul className="flex flex-col gap-1" aria-label="Câu chưa trả lời được đang mở theo lý do">
      {REASONS.map((r) => {
        const n = counts[r] ?? 0;
        return (
          <li key={r}>
            <Link
              href={`/admin/unanswered?reason=${r}`}
              className="group grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1.5 rounded-md p-2 outline-hidden hover:bg-muted/60 focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span className="text-sm">
                {REASON_LABELS[r]}
                {r === "out_of_scope" && (
                  <span className="text-muted-foreground"> · không cần xử lý</span>
                )}
              </span>
              <span className="text-sm font-semibold tabular-nums">{n}</span>
              <span className="col-span-2 h-2 overflow-hidden rounded-full bg-muted">
                <span
                  className="block h-full rounded-full"
                  style={{ width: `${(n / max) * 100}%`, background: REASON_COLORS[r] }}
                />
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

// Dải trạng thái dịch vụ rút gọn; chi tiết ở mục Hệ thống
function ServiceStrip({ ready, error }: { ready: Ready | null; error: string | null }) {
  return (
    <div
      className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border bg-card px-4 py-2.5 text-sm"
      aria-label="Trạng thái dịch vụ"
    >
      <span className="font-medium">Dịch vụ</span>
      {error && !ready && <span className="text-bad">Không kiểm được: {error}</span>}
      {!ready && !error && <span className="text-muted-foreground">Đang kiểm…</span>}
      {ready &&
        Object.entries(ready.checks).map(([name, c]) => {
          const dot = c.ok ? "bg-ok" : c.required ? "bg-bad" : "bg-seal";
          const state = c.ok ? "đang chạy" : "không trả lời";
          return (
            <span
              key={name}
              className="inline-flex items-center gap-1.5"
              title={[state, c.latency_ms !== null ? `${c.latency_ms} ms` : null, c.detail]
                .filter(Boolean)
                .join(", ")}
            >
              <span className={`size-2 rounded-full ${dot}`} aria-hidden="true" />
              {SERVICE_NAMES[name] ?? name}
              <span className="sr-only">: {state}</span>
            </span>
          );
        })}
      <Link
        href="/admin/system"
        className="ml-auto text-sm text-primary underline-offset-4 hover:underline"
      >
        Chi tiết dịch vụ
      </Link>
    </div>
  );
}

// Khối "Cần xử lý", trình bày như sổ thụ lý: mỗi việc đang chờ một dòng, viền trái màu dấu son, số
// lớn, câu chữ hành động, bấm sang mục đã lọc sẵn. Đây là điểm nhấn duy nhất của trang.
function Docket({ ready }: { ready: Ready | null }) {
  const { counts } = useAdminCounts();
  const rows: { key: string; href: string; count: number; text: string; sub?: string }[] = [];
  if (counts) {
    if (counts.unanswered_open > 0) {
      rows.push({
        key: "unanswered",
        href: "/admin/unanswered",
        count: counts.unanswered_open,
        text: "câu chưa trả lời được đang chờ",
        sub: `${REASON_LABELS.missing_document}: ${counts.unanswered_by_reason.missing_document ?? 0}, ${REASON_LABELS.retrieval_miss.toLowerCase()}: ${counts.unanswered_by_reason.retrieval_miss ?? 0}`,
      });
    }
    if (counts.feedback_new_down > 0) {
      rows.push({
        key: "down",
        href: "/admin/feedback?rating=down&status=new",
        count: counts.feedback_new_down,
        text: "đánh giá “Chưa tốt” chưa xem",
      });
    }
    if (counts.site_feedback_new > 0) {
      rows.push({
        key: "site",
        href: "/admin/feedback",
        count: counts.site_feedback_new,
        text: "góp ý mới của người dùng",
      });
    }
  }
  if (ready && ready.status !== "ok") {
    const down = Object.entries(ready.checks).filter(([, c]) => !c.ok);
    rows.push({
      key: "system",
      href: "/admin/system",
      count: down.length,
      text: ready.status === "down" ? "dịch vụ bắt buộc đang lỗi" : "dịch vụ phụ đang lỗi",
      sub: down.map(([name]) => SERVICE_NAMES[name] ?? name).join(", "),
    });
  }

  return (
    <Card className="min-w-0">
      <CardHeader>
        <CardTitle>
          <h2>Cần xử lý</h2>
        </CardTitle>
        <CardDescription>Việc đang chờ quản trị viên</CardDescription>
      </CardHeader>
      <CardContent>
        {!counts ? (
          <p className="text-sm text-muted-foreground">Đang tải…</p>
        ) : rows.length === 0 ? (
          <p className="flex items-center gap-2 rounded-lg bg-ok-soft px-3 py-3 text-sm text-ok">
            <CheckCircle2Icon className="size-4" aria-hidden="true" />
            Không có việc nào đang chờ.
          </p>
        ) : (
          <ul className="stagger flex flex-col gap-2">
            {rows.map((r) => (
              <li key={r.key}>
                <Link
                  href={r.href}
                  className="group flex items-center gap-3 rounded-r-lg border-l-4 border-seal bg-seal-soft/60 py-2.5 pr-2 pl-3 outline-hidden transition-colors hover:bg-seal-soft focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <span className="min-w-10 text-2xl font-semibold text-seal-foreground tabular-nums">
                    {r.count}
                  </span>
                  <span className="flex min-w-0 flex-1 flex-col text-sm">
                    <span className="font-medium">{r.text}</span>
                    {r.sub && <span className="text-xs text-muted-foreground">{r.sub}</span>}
                  </span>
                  <ChevronRightIcon
                    className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
