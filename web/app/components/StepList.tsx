import { describeStep } from "@/lib/steps.ts";
import type { StepEvent } from "@/lib/types.ts";

// Các bước Agent đã làm: mở khi đang chạy, gập lại khi đã có kết quả. Thời gian xử lý để ở đây chứ
// không ở dòng meta của câu trả lời: người hỏi luật không cần nó để tin câu trả lời.
export function StepList({
  steps,
  running,
  latencyMs,
}: {
  steps: StepEvent[];
  running: boolean;
  latencyMs?: number;
}) {
  if (steps.length === 0 && !running) return null;
  const seconds =
    latencyMs && latencyMs > 0
      ? ` · ${(latencyMs / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giây`
      : "";
  return (
    <details className="steps" open={running}>
      <summary>
        {running ? "Đang xử lý…" : `Các bước xử lý (${steps.length})${seconds}`}
      </summary>
      <ol>
        {steps.map((step, i) => {
          const view = describeStep(step);
          return (
            <li key={i}>
              <span>{view.title}</span>
              {view.details.length > 0 && (
                <ul>
                  {view.details.map((d, j) => (
                    <li key={j}>{d}</li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
        {running && <li className="steps-pending">…</li>}
      </ol>
    </details>
  );
}
