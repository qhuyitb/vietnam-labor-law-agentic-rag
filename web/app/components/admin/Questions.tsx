"use client";

import { ExternalLinkIcon, SearchIcon, ThumbsDownIcon, ThumbsUpIcon, XIcon } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent } from "react";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import { getQuery, listQueries } from "@/lib/api.ts";
import { formatMs } from "@/lib/chart.ts";
import { formatDateTime } from "@/lib/format.ts";
import {
  ADMIN_OUTCOME_LABELS,
  FEEDBACK_REASON_LABELS,
  OUTCOME_KEYS,
  OUTCOME_TONES,
  RATING_LABELS,
  adminOutcomeLabel,
  labelOf,
  reasonLabel,
} from "@/lib/labels.ts";
import type { Citation, QueryDetail } from "@/lib/types.ts";

import { Button, buttonVariants } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { useLoad } from "../useLoad";
import { Drawer } from "./Drawer";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader, ToneBadge } from "./ui";

type Filters = {
  date_from: string;
  date_to: string;
  outcome: string;
  rating: string;
  q: string;
  page: number;
  // Câu đang mở chi tiết (0: không mở)
  id: number;
};

const DEFAULTS: Filters = { date_from: "", date_to: "", outcome: "", rating: "", q: "", page: 1, id: 0 };
const SPEC: Record<keyof Filters, FieldSpec> = {
  date_from: { kind: "date" },
  date_to: { kind: "date" },
  outcome: { kind: "enum", values: OUTCOME_KEYS },
  rating: { kind: "enum", values: ["up", "down"] },
  q: { kind: "string" },
  page: { kind: "int", min: 1 },
  id: { kind: "int", min: 1 },
};

const OUTCOME_OPTIONS = [
  { value: "", label: "Mọi kết quả" },
  ...OUTCOME_KEYS.map((k) => ({ value: k, label: ADMIN_OUTCOME_LABELS[k] })),
];
const RATING_OPTIONS = [
  { value: "", label: "Mọi đánh giá" },
  { value: "down", label: RATING_LABELS.down },
  { value: "up", label: RATING_LABELS.up },
];

const fetchPage = (f: Filters) =>
  listQueries({
    date_from: f.date_from || undefined,
    date_to: f.date_to || undefined,
    outcome: f.outcome || undefined,
    rating: (f.rating || "") as "" | "up" | "down",
    q: f.q || undefined,
    page: f.page,
  });
const fetchOne = (id: number) => getQuery(id);

// Mục Câu hỏi: lịch sử các lượt hỏi (query_logs) để xem hệ thống đã trả lời gì. Người hỏi chỉ hiện
// "Khách" hoặc "Tài khoản #id", không hiện email. Bộ lọc, trang và câu đang mở nằm trên URL.
export function Questions() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const { data: page, error, busy } = useLoad({ ...filters, id: 0 }, fetchPage);

  function go(patch: Partial<Filters>) {
    const resetsPage = Object.keys(patch).some((k) => k !== "page" && k !== "id");
    const next = { ...filters, ...(resetsPage ? { page: 1 } : {}), ...patch };
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  const filtered =
    filters.date_from || filters.date_to || filters.outcome || filters.rating || filters.q;
  const items = page?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Câu hỏi"
        description="Lịch sử các lượt hỏi: kết quả, thời gian xử lý, trích dẫn và đánh giá của người dùng."
      />

      <div className="flex flex-wrap items-end gap-2">
        <SearchBox key={filters.q} value={filters.q} onSearch={(q) => go({ q })} />
        <div className="flex flex-col gap-1">
          <Label htmlFor="q-from" className="text-xs text-muted-foreground">
            Từ ngày
          </Label>
          <Input
            id="q-from"
            type="date"
            value={filters.date_from}
            max={filters.date_to || undefined}
            onChange={(e) => go({ date_from: e.target.value })}
            className="w-40 max-md:h-10"
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label htmlFor="q-to" className="text-xs text-muted-foreground">
            Đến ngày
          </Label>
          <Input
            id="q-to"
            type="date"
            value={filters.date_to}
            min={filters.date_from || undefined}
            onChange={(e) => go({ date_to: e.target.value })}
            className="w-40 max-md:h-10"
          />
        </div>
        <FilterSelect
          label="Kết quả"
          value={filters.outcome}
          options={OUTCOME_OPTIONS}
          onChange={(outcome) => go({ outcome })}
        />
        <FilterSelect
          label="Đánh giá"
          value={filters.rating}
          options={RATING_OPTIONS}
          onChange={(rating) => go({ rating })}
        />
        {filtered && (
          <Button
            variant="ghost"
            onClick={() => router.replace(pathname, { scroll: false })}
            className="max-md:h-10"
          >
            <XIcon />
            Bỏ lọc
          </Button>
        )}
        {page && (
          <span className="ml-auto self-center text-sm text-muted-foreground tabular-nums">
            {page.total.toLocaleString("vi-VN")} lượt hỏi
          </span>
        )}
      </div>

      {error && <ErrorNote>Không tải được lịch sử câu hỏi: {error}</ErrorNote>}

      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Thời gian</TableHead>
              <TableHead>Câu hỏi</TableHead>
              <TableHead>Kết quả</TableHead>
              <TableHead className="text-right">Xử lý</TableHead>
              <TableHead className="text-right">Trích dẫn</TableHead>
              <TableHead className="text-center">Đánh giá</TableHead>
              <TableHead>Người hỏi</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((row) => (
              <TableRow key={row.id}>
                <TableCell className="pl-4 text-muted-foreground tabular-nums max-md:order-first max-md:text-xs">
                  {formatDateTime(row.created_at)}
                </TableCell>
                <TableCell className="max-w-md whitespace-normal">
                  <button
                    type="button"
                    className="line-clamp-2 text-left font-medium underline-offset-4 outline-hidden hover:underline focus-visible:ring-2 focus-visible:ring-ring max-md:min-h-10"
                    onClick={() => go({ id: row.id })}
                  >
                    {row.question || <span className="text-muted-foreground">(đã xóa theo hạn lưu)</span>}
                  </button>
                </TableCell>
                <TableCell data-label="Kết quả">
                  <ToneBadge tone={OUTCOME_TONES[row.outcome ?? "error"]}>
                    {adminOutcomeLabel(row.outcome)}
                  </ToneBadge>
                </TableCell>
                <TableCell className="text-right tabular-nums max-md:text-left" data-label="Xử lý">
                  {formatMs(row.latency_ms)}
                </TableCell>
                <TableCell className="text-right tabular-nums max-md:text-left" data-label="Trích dẫn">
                  {row.citation_count}
                </TableCell>
                <TableCell className="text-center max-md:text-left" data-label="Đánh giá">
                  <RatingIcon rating={row.rating} />
                </TableCell>
                <TableCell className="text-muted-foreground" data-label="Người hỏi">
                  {row.asker}
                </TableCell>
              </TableRow>
            ))}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={7} className="py-10 text-center text-muted-foreground">
                  {filtered ? "Không có lượt hỏi nào khớp bộ lọc." : "Chưa có lượt hỏi nào."}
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

      <Drawer open={filters.id > 0} title="Chi tiết lượt hỏi" onClose={() => go({ id: 0 })}>
        <Detail id={filters.id} />
      </Drawer>
    </div>
  );
}

// Ô tìm theo chữ: gửi khi bấm Enter hoặc nút tìm (không gọi API theo từng phím)
function SearchBox({ value, onSearch }: { value: string; onSearch: (q: string) => void }) {
  const [text, setText] = useState(value);
  function submit(e: FormEvent) {
    e.preventDefault();
    onSearch(text.trim());
  }
  return (
    <form onSubmit={submit} className="flex min-w-60 flex-1 flex-col gap-1" role="search">
      <Label htmlFor="q-text" className="text-xs text-muted-foreground">
        Tìm trong câu hỏi
      </Label>
      <div className="relative">
        <SearchIcon
          className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          aria-hidden="true"
        />
        <Input
          id="q-text"
          type="search"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ví dụ: thử việc, 100%"
          className="pl-8 max-md:h-10"
        />
      </div>
    </form>
  );
}

function RatingIcon({ rating }: { rating: "up" | "down" | null }) {
  if (rating === "up")
    return (
      <span className="inline-flex text-ok" title={RATING_LABELS.up}>
        <ThumbsUpIcon className="size-4" aria-hidden="true" />
        <span className="sr-only">{RATING_LABELS.up}</span>
      </span>
    );
  if (rating === "down")
    return (
      <span className="inline-flex text-bad" title={RATING_LABELS.down}>
        <ThumbsDownIcon className="size-4" aria-hidden="true" />
        <span className="sr-only">{RATING_LABELS.down}</span>
      </span>
    );
  return <span className="text-muted-foreground">—</span>;
}

// Câu trả lời đã lưu là JSON `Answer`; chỉ đọc vài trường, thiếu trường thì bỏ qua
function answerParts(a: Record<string, unknown> | null): { text: string | null; citations: Citation[] } {
  if (!a) return { text: null, citations: [] };
  const text = typeof a.final_answer === "string" ? a.final_answer : null;
  const citations = Array.isArray(a.citations)
    ? (a.citations.filter((c) => c && typeof c === "object") as Citation[])
    : [];
  return { text, citations };
}

function Detail({ id }: { id: number }) {
  const { data: q, error, busy } = useLoad(id, fetchOne);
  if (error && !q) return <ErrorNote>Không tải được lượt hỏi: {error}</ErrorNote>;
  if (!q || (busy && q.id !== id)) return <p className="text-sm text-muted-foreground">Đang tải…</p>;
  return <DetailBody q={q} />;
}

function DetailBody({ q }: { q: QueryDetail }) {
  const { text, citations } = answerParts(q.answer);
  const standalone = q.standalone_question && q.standalone_question !== q.question ? q.standalone_question : null;

  return (
    <div className="flex flex-col gap-5 text-sm">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <ToneBadge tone={OUTCOME_TONES[q.outcome ?? "error"]}>{adminOutcomeLabel(q.outcome)}</ToneBadge>
          <span className="text-muted-foreground tabular-nums">{formatDateTime(q.created_at)}</span>
          <span className="text-muted-foreground">· {q.asker}</span>
        </div>
        <p className="text-base leading-relaxed font-medium">
          {q.question || <span className="text-muted-foreground">(đã xóa theo hạn lưu)</span>}
        </p>
        {standalone && (
          <p className="text-muted-foreground">
            <span className="font-medium text-foreground">Câu độc lập: </span>
            {standalone}
          </p>
        )}
      </div>

      {q.error && <ErrorNote>Lỗi khi xử lý: {q.error}</ErrorNote>}

      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Câu trả lời người dùng đã thấy</h3>
        {q.answer_unreadable ? (
          <p className="text-muted-foreground">Không đọc được câu trả lời đã lưu.</p>
        ) : text ? (
          <p className="rounded-lg border bg-muted/40 p-3 leading-relaxed whitespace-pre-wrap">{text}</p>
        ) : q.clarify_question ? (
          <p className="rounded-lg border bg-muted/40 p-3 leading-relaxed">{q.clarify_question}</p>
        ) : (
          <p className="text-muted-foreground">Không có câu trả lời.</p>
        )}
        {q.reply && (
          <p>
            <span className="font-medium">Người dùng bổ sung: </span>
            {q.reply}
          </p>
        )}
      </section>

      {citations.length > 0 && (
        <section className="flex flex-col gap-2">
          <h3 className="font-semibold">Trích dẫn</h3>
          <ol className="flex flex-col gap-2">
            {citations.map((c, i) => (
              <li key={`${c.passage_id}-${i}`} className="rounded-lg border p-3">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className="text-muted-foreground tabular-nums">[{i + 1}]</span>
                  <span className="font-medium">{c.citation}</span>
                  <ToneBadge tone={c.verified ? "ok" : "warn"}>
                    {c.verified ? "Đã kiểm trích dẫn" : "Chưa kiểm"}
                  </ToneBadge>
                </div>
                {c.quote && <p className="mt-1.5 leading-relaxed text-muted-foreground">{c.quote}</p>}
              </li>
            ))}
          </ol>
        </section>
      )}

      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Số liệu xử lý</h3>
        <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border bg-border sm:grid-cols-3">
          {(
            [
              ["Thời gian", formatMs(q.latency_ms)],
              ["Vòng truy xuất", q.iterations],
              ["Lượt tool", q.tool_calls],
              ["Lượt LLM", q.llm_calls],
              ["Token vào", q.prompt_tokens.toLocaleString("vi-VN")],
              ["Token ra", q.completion_tokens.toLocaleString("vi-VN")],
            ] as const
          ).map(([k, v]) => (
            <div key={k} className="bg-card p-2.5">
              <dt className="text-xs text-muted-foreground">{k}</dt>
              <dd className="font-medium tabular-nums">{v}</dd>
            </div>
          ))}
        </dl>
      </section>

      {q.feedback && (
        <section className="flex flex-col gap-2">
          <h3 className="font-semibold">Đánh giá của người dùng</h3>
          <div className="flex flex-col gap-1.5 rounded-lg border p-3">
            <div className="flex items-center gap-2">
              <RatingIcon rating={q.feedback.rating === "up" ? "up" : "down"} />
              <span className="font-medium">
                {q.feedback.rating === "up" ? RATING_LABELS.up : RATING_LABELS.down}
              </span>
              <span className="text-muted-foreground tabular-nums">
                {formatDateTime(q.feedback.created_at)}
              </span>
            </div>
            {q.feedback.reasons.length > 0 && (
              <p>{q.feedback.reasons.map((r) => labelOf(FEEDBACK_REASON_LABELS, r)).join(", ")}</p>
            )}
            {q.feedback.comment && <p className="text-muted-foreground">“{q.feedback.comment}”</p>}
          </div>
        </section>
      )}

      {q.escalation_id !== null && (
        <Link
          href={`/admin/unanswered?id=${q.escalation_id}`}
          className={buttonVariants({ variant: "outline", className: "self-start max-md:h-10" })}
        >
          <ExternalLinkIcon />
          Xem trong Câu chưa trả lời được
          {q.escalation_reason && (
            <span className="text-muted-foreground">({reasonLabel(q.escalation_reason)})</span>
          )}
        </Link>
      )}
    </div>
  );
}
