"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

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

import { ChevronRightIcon, RefreshIcon } from "../chat/icons";
import { useLoad } from "../useLoad";
import { useAdminCounts } from "./AdminShell";
import { BarList } from "./charts/BarList";
import { LineChart } from "./charts/LineChart";
import { StackedBars } from "./charts/StackedBars";
import { StatCard, type Delta } from "./StatCard";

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

const OUTCOME_SERIES = OUTCOME_KEYS.map((key) => ({
  key,
  label: ADMIN_OUTCOME_LABELS[key],
  color: OUTCOME_COLORS[key],
}));

const RATING_SERIES = (["up", "down"] as const).map((key) => ({
  key,
  label: RATING_LABELS[key],
  color: RATING_COLORS[key],
}));

// Mức đổi của số có thể vắng (phân vị khi kỳ không có câu nào)
const deltaOf = (cur: number | null, prev: number | null): Delta =>
  cur === null || prev === null ? { text: "—", dir: "flat" } : delta(cur, prev);

// Trang Tổng quan: thẻ số so với kỳ trước, biểu đồ theo ngày, việc cần xử lý, dịch vụ. Đọc `?days=`
// nên trang (app/(admin)/admin/page.tsx) phải bọc trong Suspense.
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
  const dayKeys = byDay.map((d) => d.day);

  return (
    <div className="adm-page">
      <div className="adm-page-head">
        <div>
          <h1>Tổng quan</h1>
          <p className="muted">
            Hoạt động hỏi đáp {days} ngày gần nhất theo giờ Việt Nam, so với {days} ngày trước đó.
          </p>
        </div>
        <div className="adm-head-actions">
          <div className="adm-segmented" role="group" aria-label="Khoảng thời gian">
            {([7, 30] as const).map((d) => (
              <button
                key={d}
                type="button"
                aria-pressed={days === d}
                onClick={() => setDays(d)}
              >
                {d} ngày
              </button>
            ))}
          </div>
          <button type="button" className="secondary adm-btn" onClick={reload} disabled={busy}>
            <RefreshIcon />
            {busy ? "Đang tải…" : "Tải lại"}
          </button>
        </div>
      </div>

      <ServiceStrip ready={ready} error={readyError} />
      {error && <p className="error">Không tải được thống kê: {error}</p>}

      <section className="adm-stats" aria-label="Chỉ số chính" aria-busy={busy}>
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
          label="Câu chưa trả lời được đang mở"
          value={counts ? String(counts.unanswered_open) : "—"}
          hint="Không tính câu ngoài phạm vi"
          href="/admin/unanswered"
        />
      </section>

      <div className="adm-grid">
        <section className="adm-card adm-panel adm-span-2">
          <header className="adm-panel-head">
            <h2>Kết quả theo ngày</h2>
            <span className="muted small">Số câu hỏi mỗi ngày theo kết quả</span>
          </header>
          <StackedBars
            label={`Số câu hỏi mỗi ngày trong ${days} ngày, tách theo kết quả`}
            days={dayKeys}
            series={OUTCOME_SERIES}
            values={byDay.map((d) => OUTCOME_KEYS.map((k) => d[k]))}
            emptyText={stats ? "Chưa có câu hỏi" : "Đang tải…"}
            totalLabel="Tổng số câu"
            hrefFor={(day) => `/admin/questions?date_from=${day}&date_to=${day}`}
          />
        </section>

        <section className="adm-card adm-panel">
          <header className="adm-panel-head">
            <h2>Cần xử lý</h2>
          </header>
          <TodoList ready={ready} />
        </section>

        <section className="adm-card adm-panel">
          <header className="adm-panel-head">
            <h2>Thời gian trả lời</h2>
            <span className="muted small">p50 và p95 mỗi ngày</span>
          </header>
          <LineChart
            label={`Thời gian trả lời p50 và p95 mỗi ngày trong ${days} ngày`}
            days={dayKeys}
            series={[
              {
                key: "p50",
                label: "p50",
                color: "var(--adm-c-p50)",
                values: byDay.map((d) => d.p50_ms),
              },
              {
                key: "p95",
                label: "p95",
                color: "var(--adm-c-p95)",
                values: byDay.map((d) => d.p95_ms),
              },
            ]}
            format={formatMs}
            emptyText={stats ? "Chưa có câu hỏi" : "Đang tải…"}
            height={170}
          />
        </section>

        <section className="adm-card adm-panel">
          <header className="adm-panel-head">
            <h2>Đánh giá theo ngày</h2>
            <span className="muted small">Lượt bấm mỗi ngày</span>
          </header>
          <StackedBars
            label={`Số lượt đánh giá Hữu ích và Chưa tốt mỗi ngày trong ${days} ngày`}
            days={dayKeys}
            series={RATING_SERIES}
            values={byDay.map((d) => [d.up, d.down])}
            emptyText={stats ? "Chưa có đánh giá" : "Đang tải…"}
            totalLabel="Tổng lượt"
            height={170}
          />
        </section>

        <section className="adm-card adm-panel">
          <header className="adm-panel-head">
            <h2>Câu chưa trả lời được</h2>
            <span className="muted small">Đang mở theo lý do</span>
          </header>
          {counts ? (
            <BarList
              label="Câu chưa trả lời được đang mở theo lý do"
              items={REASONS.map((r) => ({
                key: r,
                label: REASON_LABELS[r],
                value: counts.unanswered_by_reason[r] ?? 0,
                color: REASON_COLORS[r],
                note: r === "out_of_scope" ? "không cần xử lý" : undefined,
                href: `/admin/unanswered?reason=${r}`,
              }))}
            />
          ) : (
            <p className="muted small">Đang tải…</p>
          )}
        </section>
      </div>
    </div>
  );
}

// Dải trạng thái dịch vụ rút gọn; bấm "Chi tiết" sang mục Hệ thống
function ServiceStrip({ ready, error }: { ready: Ready | null; error: string | null }) {
  return (
    <div className="adm-card adm-services" aria-label="Trạng thái dịch vụ">
      <span className="adm-services-title">Dịch vụ</span>
      {error && !ready && <span className="adm-service bad">Không kiểm được: {error}</span>}
      {!ready && !error && <span className="muted small">Đang kiểm…</span>}
      {ready &&
        Object.entries(ready.checks).map(([name, c]) => {
          const tone = c.ok ? "ok" : c.required ? "bad" : "warn";
          const state = c.ok ? "đang chạy" : "không trả lời";
          return (
            <span
              key={name}
              className={`adm-service ${tone}`}
              title={[state, c.latency_ms !== null ? `${c.latency_ms} ms` : null, c.detail]
                .filter(Boolean)
                .join(" · ")}
            >
              <span className="adm-dot-status" aria-hidden="true" />
              {SERVICE_NAMES[name] ?? name}
              <span className="adm-sr-only">: {state}</span>
            </span>
          );
        })}
      <Link href="/admin/system" className="adm-services-more">
        Chi tiết dịch vụ
      </Link>
    </div>
  );
}

// Khối "Cần xử lý": mỗi dòng là link sang mục đã lọc sẵn
function TodoList({ ready }: { ready: Ready | null }) {
  const { counts } = useAdminCounts();
  if (!counts) return <p className="muted small">Đang tải…</p>;

  const down = ready ? Object.entries(ready.checks).filter(([, c]) => !c.ok) : [];
  const rows: { key: string; href: string; count: string; text: string; sub?: string; tone: string }[] =
    [];
  if (counts.unanswered_open > 0) {
    rows.push({
      key: "unanswered",
      href: "/admin/unanswered",
      count: String(counts.unanswered_open),
      text: "câu chưa trả lời được đang mở",
      sub: `${REASON_LABELS.missing_document}: ${counts.unanswered_by_reason.missing_document ?? 0}, ${REASON_LABELS.retrieval_miss.toLowerCase()}: ${counts.unanswered_by_reason.retrieval_miss ?? 0}`,
      tone: "warn",
    });
  }
  if (counts.feedback_new_down > 0) {
    rows.push({
      key: "down",
      href: "/admin/feedback?rating=down&status=new",
      count: String(counts.feedback_new_down),
      text: "đánh giá “Chưa tốt” chưa xử lý",
      tone: "bad",
    });
  }
  if (counts.site_feedback_new > 0) {
    rows.push({
      key: "site",
      href: "/admin/feedback",
      count: String(counts.site_feedback_new),
      text: "góp ý mới của người dùng",
      tone: "info",
    });
  }
  if (ready && ready.status !== "ok") {
    rows.push({
      key: "system",
      href: "/admin/system",
      count: String(down.length),
      text: ready.status === "down" ? "dịch vụ bắt buộc đang lỗi" : "dịch vụ phụ đang lỗi",
      sub: down.map(([name]) => SERVICE_NAMES[name] ?? name).join(", "),
      tone: "bad",
    });
  }

  if (rows.length === 0) {
    return (
      <div className="adm-todo-empty">
        <span className="adm-todo-check" aria-hidden="true">
          ✓
        </span>
        <p>Không có việc cần xử lý.</p>
      </div>
    );
  }
  return (
    <ul className="adm-todo">
      {rows.map((r) => (
        <li key={r.key}>
          <Link href={r.href} className={`adm-todo-row adm-tone-${r.tone}`}>
            <span className="adm-todo-count">{r.count}</span>
            <span className="adm-todo-text">
              {r.text}
              {r.sub && <span className="muted small">{r.sub}</span>}
            </span>
            <ChevronRightIcon />
          </Link>
        </li>
      ))}
    </ul>
  );
}
