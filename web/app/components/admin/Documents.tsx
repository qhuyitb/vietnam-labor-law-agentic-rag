"use client";

import { BanIcon, CircleCheckIcon, ExternalLinkIcon, SearchIcon } from "lucide-react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { toast } from "sonner";

import { readFilters, writeFilters, type FieldSpec } from "@/lib/adminQuery.ts";
import {
  disableDocument,
  enableDocument,
  errorMessage,
  getDocument,
  listDocuments,
  type DocumentFilters,
} from "@/lib/api.ts";
import { formatDate, formatDateTime } from "@/lib/format.ts";
import { EFFECT_LABELS, effectLabel, effectTone, relationDirection } from "@/lib/labels.ts";
import type { LegalDocumentDetail } from "@/lib/types.ts";

import { Button, buttonVariants } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

import { useLoad } from "../useLoad";
import { Dialog } from "./Dialog";
import { Drawer } from "./Drawer";
import { AdminPager, CARD_TABLE, ErrorNote, FilterSelect, PageHeader, ToneBadge } from "./ui";

type Filters = {
  q: string;
  eff: string;
  // "": mọi tình trạng; active: đang dùng; disabled: đã ngừng dùng
  use: string;
  conflict: boolean;
  page: number;
  // doc_id đang mở chi tiết ("": không mở)
  id: string;
};

const DEFAULTS: Filters = { q: "", eff: "", use: "", conflict: false, page: 1, id: "" };
const SPEC: Record<keyof Filters, FieldSpec> = {
  q: { kind: "string" },
  eff: { kind: "enum", values: Object.keys(EFFECT_LABELS) },
  use: { kind: "enum", values: ["active", "disabled"] },
  conflict: { kind: "bool" },
  page: { kind: "int", min: 1 },
  id: { kind: "string" },
};

const USE_TO_API: Record<string, DocumentFilters["disabled"]> = { "": "", active: "false", disabled: "true" };

const fetchPage = (p: { f: Filters; round: number }) =>
  listDocuments({
    q: p.f.q || undefined,
    eff_effect: p.f.eff || undefined,
    disabled: USE_TO_API[p.f.use],
    conflict: p.f.conflict || undefined,
    page: p.f.page,
  });
const fetchOne = (p: { id: string; round: number }) => getDocument(p.id);

const count = (n: number | null) => (n === null ? "không đếm được" : n.toLocaleString("vi-VN"));

// AD04: xem kho văn bản và cho ngừng/dùng lại một văn bản. Không sửa nội dung văn bản ở đây; thêm hay
// cập nhật văn bản đi qua pipeline nạp dữ liệu (AD05). Ngừng/dùng lại chỉ làm trong khung chi tiết.
export function Documents() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const filters = readFilters(params, DEFAULTS, SPEC);
  const [round, setRound] = useState(0);
  const { data: page, error, busy } = useLoad({ f: { ...filters, id: "" }, round }, fetchPage);
  const [draft, setDraft] = useState(filters.q);
  const [pending, setPending] = useState<LegalDocumentDetail | null>(null);

  function go(patch: Partial<Filters>) {
    const resetsPage = Object.keys(patch).some((k) => k !== "page" && k !== "id");
    const next = { ...filters, ...(resetsPage ? { page: 1 } : {}), ...patch };
    router.replace(pathname + writeFilters(next, DEFAULTS), { scroll: false });
  }

  function search(e: FormEvent) {
    e.preventDefault();
    go({ q: draft.trim() });
  }

  async function confirm(note: string) {
    const doc = pending;
    if (!doc) return;
    setPending(null);
    const name = doc.doc_num ?? doc.title;
    try {
      if (doc.disabled) await enableDocument(doc.doc_id);
      else await disableDocument(doc.doc_id, note);
      toast.success(doc.disabled ? `Đã dùng lại ${name}` : `Đã ngừng dùng ${name}`);
      setRound((n) => n + 1);
    } catch (e) {
      toast.error(errorMessage(e));
    }
  }

  const items = page?.items ?? [];

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Văn bản"
        description="Kho văn bản pháp luật đã nạp. Văn bản ngừng dùng không được trích dẫn trong câu trả lời; thêm hay cập nhật văn bản đi qua pipeline nạp dữ liệu."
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
            placeholder="Tìm theo số hiệu hoặc tên, bấm Enter"
            aria-label="Tìm văn bản"
            className="pl-8 max-md:h-10"
          />
        </form>
        <FilterSelect
          label="Hiệu lực"
          value={filters.eff}
          options={[
            { value: "", label: "Mọi hiệu lực" },
            ...Object.entries(EFFECT_LABELS).map(([value, label]) => ({ value, label })),
          ]}
          onChange={(eff) => go({ eff })}
        />
        <FilterSelect
          label="Tình trạng sử dụng"
          value={filters.use}
          options={[
            { value: "", label: "Đang dùng và đã ngừng" },
            { value: "active", label: "Đang dùng" },
            { value: "disabled", label: "Đã ngừng dùng" },
          ]}
          onChange={(use) => go({ use })}
        />
        <Label className="flex items-center gap-2 text-sm font-normal max-md:min-h-10">
          <Checkbox checked={filters.conflict} onCheckedChange={(c) => go({ conflict: Boolean(c) })} />
          Chỉ văn bản mâu thuẫn hiệu lực
        </Label>
        {page && (
          <span className="ml-auto text-sm text-muted-foreground tabular-nums">
            {page.total.toLocaleString("vi-VN")} văn bản
          </span>
        )}
      </div>

      {error && <ErrorNote>Không tải được kho văn bản: {error}</ErrorNote>}

      <div className="rounded-xl border bg-card max-md:border-0 max-md:bg-transparent">
        <Table className={CARD_TABLE} aria-busy={busy}>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Số hiệu</TableHead>
              <TableHead>Tên văn bản</TableHead>
              <TableHead>Ban hành</TableHead>
              <TableHead className="pr-4">Hiệu lực</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="stagger">
            {items.map((d) => (
              <TableRow key={d.doc_id} data-state={filters.id === d.doc_id ? "selected" : undefined}>
                <TableCell className="pl-4 font-medium whitespace-nowrap">{d.doc_num ?? d.doc_id}</TableCell>
                <TableCell className="max-w-xl whitespace-normal">
                  <button
                    type="button"
                    className="line-clamp-2 text-left underline-offset-4 outline-hidden hover:underline focus-visible:ring-2 focus-visible:ring-ring max-md:min-h-10"
                    onClick={() => go({ id: d.doc_id })}
                  >
                    {d.title}
                  </button>
                </TableCell>
                <TableCell className="text-muted-foreground tabular-nums" data-label="Ban hành">
                  {d.issue_date ? formatDate(d.issue_date) : "—"}
                </TableCell>
                <TableCell className="pr-4" data-label="Hiệu lực">
                  <div className="flex flex-wrap gap-1">
                    <ToneBadge tone={effectTone(d.eff_effect)}>{effectLabel(d.eff_effect)}</ToneBadge>
                    {d.validity_conflict && <ToneBadge tone="warn">Mâu thuẫn</ToneBadge>}
                    {d.disabled && <ToneBadge tone="bad">Đã ngừng dùng</ToneBadge>}
                  </div>
                </TableCell>
              </TableRow>
            ))}
            {page && items.length === 0 && (
              <TableRow>
                <TableCell colSpan={4} className="py-10 text-center text-muted-foreground">
                  Không có văn bản nào khớp.
                </TableCell>
              </TableRow>
            )}
            {!page && !error && (
              <TableRow>
                <TableCell colSpan={4} className="py-10 text-center text-muted-foreground">
                  Đang tải…
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </div>

      {page && <AdminPager page={page} busy={busy} onPage={(n) => go({ page: n })} />}

      <Drawer open={filters.id !== ""} title="Chi tiết văn bản" onClose={() => go({ id: "" })}>
        <Detail id={filters.id} round={round} onToggle={setPending} />
      </Drawer>

      <Dialog
        open={pending !== null}
        title={
          pending?.disabled
            ? `Dùng lại ${pending.doc_num ?? pending.title}`
            : `Ngừng dùng ${pending?.doc_num ?? pending?.title ?? ""}`
        }
        description={
          pending?.disabled
            ? "Hệ thống trích dẫn lại văn bản này trong câu trả lời. Ghi chú lưu vào nhật ký."
            : "Hệ thống sẽ không trích dẫn văn bản này nữa cho tới khi dùng lại. Lý do lưu vào nhật ký."
        }
        confirmLabel={pending?.disabled ? "Dùng lại" : "Ngừng dùng"}
        danger={!pending?.disabled}
        reasonRequired={!pending?.disabled}
        onClose={() => setPending(null)}
        onConfirm={(note) => void confirm(note)}
      />
    </div>
  );
}

function Detail({
  id,
  round,
  onToggle,
}: {
  id: string;
  round: number;
  onToggle: (doc: LegalDocumentDetail) => void;
}) {
  const { data: doc, error, busy } = useLoad({ id, round }, fetchOne);
  if (error && !doc) return <ErrorNote>Không tải được văn bản: {error}</ErrorNote>;
  if (!doc || (busy && doc.doc_id !== id)) return <p className="text-sm text-muted-foreground">Đang tải…</p>;

  const period = [doc.eff_from && formatDate(doc.eff_from), doc.eff_to && formatDate(doc.eff_to)];
  const facts: [string, ReactNode][] = [
    ["Loại văn bản", doc.doc_type ?? "chưa rõ"],
    ["Cơ quan ban hành", doc.agency_name ?? "chưa rõ"],
    ["Ngày ban hành", doc.issue_date ? formatDate(doc.issue_date) : "chưa rõ"],
    [
      "Hiệu lực",
      <>
        {effectLabel(doc.eff_effect)}
        {doc.eff_status_name && <span className="text-muted-foreground"> ({doc.eff_status_name})</span>}
      </>,
    ],
    [
      "Thời gian hiệu lực",
      <>
        {period[0] || period[1] ? `${period[0] || "?"} – ${period[1] || "nay"}` : "chưa rõ"}
        {doc.eff_to_inferred && (
          <span className="text-muted-foreground"> (suy ra hết hiệu lực {formatDate(doc.eff_to_inferred)})</span>
        )}
      </>,
    ],
    ["Số Điều / Khoản", `${count(doc.articles)} / ${count(doc.clauses)}`],
  ];
  if (doc.is_consolidated) facts.push(["Văn bản hợp nhất", "Có"]);
  if (doc.superseded_by_doc_id) facts.push(["Bị thay thế bởi", doc.superseded_by_doc_id]);
  if (doc.validity_conflict_note) facts.push(["Ghi chú mâu thuẫn", doc.validity_conflict_note]);
  if (doc.validity_hint) facts.push(["Gợi ý hiệu lực", doc.validity_hint]);
  facts.push(["Cập nhật dữ liệu", doc.updated_at ? formatDateTime(doc.updated_at) : "chưa rõ"]);

  return (
    <div className="flex flex-col gap-5 text-sm">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-1">
          <ToneBadge tone={effectTone(doc.eff_effect)}>{effectLabel(doc.eff_effect)}</ToneBadge>
          {doc.validity_conflict && <ToneBadge tone="warn">Mâu thuẫn</ToneBadge>}
          {doc.disabled && <ToneBadge tone="bad">Đã ngừng dùng</ToneBadge>}
        </div>
        <p className="font-semibold">{doc.doc_num ?? doc.doc_id}</p>
        <p className="text-base leading-relaxed">{doc.title}</p>
      </div>

      {doc.disabled && (
        <div className="rounded-lg bg-bad-soft p-3 text-bad">
          <p className="font-medium">
            Đang ngừng sử dụng{doc.disabled_at && ` từ ${formatDateTime(doc.disabled_at)}`}
          </p>
          {doc.disabled_reason && <p className="mt-1">Lý do: {doc.disabled_reason}</p>}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        {doc.disabled ? (
          <Button onClick={() => onToggle(doc)} className="max-md:h-10">
            <CircleCheckIcon />
            Dùng lại
          </Button>
        ) : (
          <Button variant="destructive" onClick={() => onToggle(doc)} className="max-md:h-10">
            <BanIcon />
            Ngừng dùng
          </Button>
        )}
        {doc.source_url && (
          <a
            href={doc.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className={buttonVariants({ variant: "outline", className: "max-md:h-10" })}
          >
            <ExternalLinkIcon />
            Xem trên vbpl.vn
          </a>
        )}
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5">
        {facts.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">
          Văn bản liên quan ({count(doc.relation_total)}
          {doc.relation_total > doc.relations.length && `, hiện ${doc.relations.length}`})
        </h3>
        {doc.relations.length === 0 ? (
          <p className="text-muted-foreground">Không có quan hệ nào.</p>
        ) : (
          <ul className="flex flex-col divide-y rounded-lg border">
            {doc.relations.map((r, i) => (
              <li key={`${r.direction}-${r.other_doc_id}-${r.label}-${i}`} className="p-2.5">
                <span className="text-xs text-muted-foreground">
                  {relationDirection(r.direction)}, {r.label}
                </span>
                <div className="flex flex-wrap items-center gap-1.5">
                  <span>
                    {r.other_doc_num ?? r.other_doc_id}
                    {r.other_title && ` – ${r.other_title}`}
                  </span>
                  {!r.in_corpus && <ToneBadge tone="unknown">Ngoài kho</ToneBadge>}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
