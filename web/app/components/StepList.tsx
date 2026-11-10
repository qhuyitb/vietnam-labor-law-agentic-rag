import { describeStep } from "@/lib/steps.ts";
import type { StepEvent } from "@/lib/types.ts";

// Các bước Agent đã làm: mở khi đang chạy, gập lại khi đã có kết quả
export function StepList({ steps, running }: { steps: StepEvent[]; running: boolean }) {
  if (steps.length === 0 && !running) return null;
  return (
    <details className="steps" open={running}>
      <summary>
        {running ? "Đang xử lý…" : `Các bước xử lý (${steps.length})`}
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
