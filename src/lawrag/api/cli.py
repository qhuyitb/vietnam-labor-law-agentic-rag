"""Hỏi một câu từ dòng lệnh, không cần bật API: `make ask Q="..."`.

Dùng cùng `AgentService` với API (cùng checkpointer, cùng ghi `query_logs`), để chạy thử end-to-end
và để `eval/` gọi lại. In từng bước rồi câu trả lời; đang chờ hỏi lại thì in câu hỏi lại và
`thread_id` để trả lời bằng `--resume`.

    .venv/bin/python -m lawrag.api.cli "Làm thêm giờ ngày lễ được trả bao nhiêu?"
    .venv/bin/python -m lawrag.api.cli --resume <thread_id> "hợp đồng không xác định thời hạn"
    .venv/bin/python -m lawrag.api.cli --baseline "..."
"""

from __future__ import annotations

import argparse
import json
import sys

from lawrag.api.service import AgentService
from lawrag.config import get_settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "question", help="câu hỏi, hoặc câu trả lời cho lượt hỏi lại khi có --resume"
    )
    parser.add_argument("--resume", metavar="THREAD_ID", help="trả lời câu hỏi lại của thread này")
    parser.add_argument("--baseline", action="store_true", help="graph baseline (cấu hình 3)")
    parser.add_argument("--json", action="store_true", help="in toàn bộ kết quả dạng JSON")
    args = parser.parse_args(argv)

    service = AgentService.from_settings(get_settings(), baseline=args.baseline)
    try:
        if args.resume:
            response = service.resume(args.resume, args.question)
        else:
            response = None
            for ev in service.stream(args.question):
                if ev["event"] == "step":
                    d = ev["data"]
                    extra = {k: v for k, v in d.items() if k not in ("node", "label")}
                    print(
                        f"[{d['label']}] {json.dumps(extra, ensure_ascii=False) if extra else ''}"
                    )
                elif ev["event"] == "answer":
                    from lawrag.api.schemas import AnswerResponse

                    response = AnswerResponse.model_validate(ev["data"])
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc

    assert response is not None
    if args.json:
        print(response.model_dump_json(indent=2))
        return 0
    if response.interrupt:
        print(f"\nAgent hỏi lại: {response.interrupt}")
        print(f'Trả lời bằng: python -m lawrag.api.cli --resume {response.thread_id} "..."')
        return 0
    print(f"\n[{response.outcome}] {response.latency_ms} ms, {response.tool_calls} lượt tool\n")
    print(response.answer)
    return 0


if __name__ == "__main__":
    sys.exit(main())
