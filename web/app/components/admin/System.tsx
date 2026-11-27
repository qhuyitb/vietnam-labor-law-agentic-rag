"use client";

import { RefreshCwIcon, TriangleAlertIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import { getCorpusStatus, getReady } from "@/lib/api.ts";
import { formatDate, formatDateTime } from "@/lib/format.ts";
import type { Ready } from "@/lib/types.ts";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

import { useLoad } from "../useLoad";
import { ErrorNote, PageHeader, ToneBadge } from "./ui";

// Tên dịch vụ của /ready cho người đọc. Nhãn LLM tính theo loại provider đang cấu hình.
const SERVICES: Record<string, string> = {
  postgres: "PostgreSQL (tài khoản, hội thoại, kho văn bản)",
  qdrant: "Qdrant (chỉ mục tìm kiếm)",
  reranker: "Reranker (sắp đoạn luật)",
  redis: "Redis (giới hạn số câu hỏi, cache truy xuất)",
};

function llmLabel(kind: string | undefined): string {
  if (!kind) return "Mô hình ngôn ngữ";
  return kind === "vllm"
    ? "Mô hình ngôn ngữ (vLLM self-host)"
    : `Mô hình ngôn ngữ (provider dự phòng: ${kind})`;
}

const READY: Record<Ready["status"], { text: string; tone: "ok" | "warn" | "bad" }> = {
  ok: { text: "Trả lời được câu hỏi", tone: "ok" },
  degraded: { text: "Trả lời được, một dịch vụ phụ đang lỗi", tone: "warn" },
  down: { text: "Chưa trả lời được câu hỏi", tone: "bad" },
};

const count = (n: number | null) => (n === null ? "không đếm được" : n.toLocaleString("vi-VN"));

// AD06: trạng thái dịch vụ (từ /ready) và kho dữ liệu (từ /admin/corpus-status). Việc cần chú ý lên đầu.
export function System() {
  const [round, setRound] = useState(0);
  const { data: status, error, busy } = useLoad(round, getCorpusStatus);
  const { data: ready, error: readyError } = useLoad(round, getReady);

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title="Hệ thống"
        description="Dịch vụ đang chạy và tình trạng kho dữ liệu, chỉ mục."
        actions={
          <Button variant="outline" onClick={() => setRound((n) => n + 1)} disabled={busy} className="max-md:h-10">
            <RefreshCwIcon className={busy ? "animate-spin" : undefined} />
            {busy ? "Đang tải…" : "Tải lại"}
          </Button>
        }
      />

      {error && <ErrorNote>Không tải được trạng thái kho: {error}</ErrorNote>}
      {status && status.warnings.length > 0 && (
        <div className="flex gap-3 rounded-xl border border-seal/40 bg-seal-soft/60 p-4 text-sm" role="status">
          <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-seal" aria-hidden="true" />
          <div>
            <p className="font-medium">Cần chú ý</p>
            <ul className="mt-1 list-disc pl-4">
              {status.warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>
              <h2>Dịch vụ</h2>
            </CardTitle>
            <CardDescription>Kiểm lúc tải trang; rê chuột lên trạng thái để xem chi tiết</CardDescription>
          </CardHeader>
          <CardContent>
            {readyError && !ready && <ErrorNote>Không kiểm được dịch vụ: {readyError}</ErrorNote>}
            {!ready && !readyError && <p className="text-sm text-muted-foreground">Đang kiểm…</p>}
            {ready && (
              <dl className="divide-y text-sm">
                <KV label="Tổng thể">
                  <ToneBadge tone={READY[ready.status].tone}>{READY[ready.status].text}</ToneBadge>
                </KV>
                {Object.entries(ready.checks).map(([name, c]) => (
                  <KV
                    key={name}
                    label={name === "llm" ? llmLabel(status?.llm_provider_kind) : (SERVICES[name] ?? name)}
                  >
                    <div className="flex flex-col items-start gap-0.5 sm:items-end">
                      <ToneBadge tone={c.ok ? "ok" : c.required ? "bad" : "warn"}>
                        {c.ok ? "Đang chạy" : "Không trả lời"}
                        {c.ok && c.latency_ms !== null && ` · ${c.latency_ms} ms`}
                      </ToneBadge>
                      {c.detail && <span className="text-xs text-muted-foreground">{c.detail}</span>}
                    </div>
                  </KV>
                ))}
              </dl>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>
              <h2>Kho dữ liệu</h2>
            </CardTitle>
            <CardDescription>Văn bản trong PostgreSQL và chỉ mục Qdrant</CardDescription>
          </CardHeader>
          <CardContent>
            {!status && !error && <p className="text-sm text-muted-foreground">Đang tải…</p>}
            {status && (
              <dl className="divide-y text-sm">
                <KV label="Văn bản">{count(status.documents)}</KV>
                <KV label="Điều / Khoản">
                  {count(status.articles)} / {count(status.clauses)}
                </KV>
                <KV label="Đoạn trong chỉ mục">{count(status.chunks)}</KV>
                <KV label="Văn bản mâu thuẫn hiệu lực">{count(status.validity_conflicts)}</KV>
                <KV label="Văn bản đang ngừng dùng">{count(status.disabled_documents)}</KV>
                <KV label="Câu chưa trả lời được đang mở">{count(status.open_escalations)}</KV>
                <KV label="Ngày snapshot">
                  {status.snapshot_date ? formatDate(status.snapshot_date) : "chưa có"}
                </KV>
                <KV label="Nạp dữ liệu lần cuối">
                  {status.last_loaded_at ? formatDateTime(status.last_loaded_at) : "chưa rõ"}
                </KV>
                <KV label="Collection Qdrant">{status.collection}</KV>
                <KV label="Tình trạng chỉ mục">
                  <ToneBadge tone={status.index_status === "green" ? "ok" : "warn"}>
                    {status.index_status ?? "không kết nối được"}
                  </ToneBadge>
                </KV>
                <KV label="Mã chỉ mục">
                  <span className="break-all">{status.index_id ?? "chưa có"}</span>
                </KV>
              </dl>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

function KV({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1 py-2.5 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium tabular-nums sm:text-right">{children}</dd>
    </div>
  );
}
