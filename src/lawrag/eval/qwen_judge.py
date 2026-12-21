"""Backend Qwen3-32B cho judge (deviation #79, từ 14/12): hỏi vLLM tự host qua API OpenAI-compatible.

Câu hỏi giữ nguyên như `jev_judge.build_request` (cùng id, cùng lời), nên chỉ số tính y hệt. Một
request chat cho mỗi lần hỏi một câu: system nêu cách trả lời, user là JSON `{state, questions}`.
Đầu ra bị ép bằng structured output của vLLM (`response_format` json_schema), mỗi id một trường:

| kiểu câu hỏi | trường trong schema | đổi thành (dạng phản hồi của Jev) |
|---|---|---|
| `noul` | boolean | `{"noul": 1.0}` hoặc `{"noul": 0.0}` |
| `choice` | enum `supported`/`contradicted`/`not_addressed` | xác suất 1 cho lựa chọn, 0 cho còn lại |
| `score` | enum số nguyên 0-4 | xác suất 1 cho mức đó |

Phán quyết cứng nên `metrics_from_probs` dùng nguyên; `--repeats n` hỏi n lần với seed
`judge_seed + i` rồi lấy trung bình (temperature 0 thì các lần gần như trùng nhau, nên mặc định
hỏi một lần). Tắt thinking mode (`agent.llm.thinking_body`). Phản hồi không đọc được (không phải
JSON, bị cắt vì `max_tokens`) thành lỗi của lần hỏi đó, không làm dừng lệnh chấm; một trường sai
kiểu thì id đó vào danh sách `unparsed` như với Jev.

Nơi chạy: vLLM trên Modal (`deploy/modal_judge.py`, `make judge-up`) hoặc trên máy Vast; code chỉ
đọc `JUDGE_BASE_URL`, `JUDGE_MODEL`, `JUDGE_API_KEY`.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import requests

from lawrag.agent.llm import thinking_body
from lawrag.config import Settings
from lawrag.eval.jev_judge import FAITH_OPTIONS, LEVELS, Lang, post_json

SYSTEM: dict[Lang, str] = {
    "en": (
        "You evaluate answers about Vietnamese labour law. The user message is a JSON object with "
        "`state` (question, answer, reference_answer, passages) and `questions`. Each question "
        "has a `type`, `instructions` and `criteria`; names in backticks refer to fields of "
        "`state`. Judge only from `state`, never from your own knowledge of the law. Answer every "
        "question id in one JSON object:\n"
        "- type `noul`: true if the `true` criterion holds, otherwise false;\n"
        "- type `choice`: the name of the one option in `criteria` that fits;\n"
        "- type `score`: the index (0-4) of the item in `criteria` that fits best."
    ),
    "vi": (
        "Bạn chấm câu trả lời về pháp luật lao động Việt Nam. Tin nhắn của người dùng là một "
        "object JSON gồm `state` (question, answer, reference_answer, passages) và `questions`. "
        "Mỗi câu hỏi có `type`, `instructions` và `criteria`; tên trong dấu backtick là trường của "
        "`state`. Chỉ phán xét dựa trên `state`, không dùng hiểu biết riêng về pháp luật. Trả lời "
        "mọi id câu hỏi trong một object JSON:\n"
        "- kiểu `noul`: true nếu tiêu chí `true` đúng, ngược lại false;\n"
        "- kiểu `choice`: tên của đúng một lựa chọn trong `criteria`;\n"
        "- kiểu `score`: chỉ số (0-4) của mục trong `criteria` khớp nhất."
    ),
}


def verdict_schema(questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """JSON schema của đầu ra: mỗi id câu hỏi một trường bắt buộc, kiểu theo loại câu hỏi."""
    props: dict[str, Any] = {}
    for qid, q in questions.items():
        if q["type"] == "noul":
            props[qid] = {"type": "boolean"}
        elif q["type"] == "choice":
            props[qid] = {"type": "string", "enum": list(q["criteria"])}
        else:
            props[qid] = {"type": "integer", "enum": list(range(LEVELS))}
    return {
        "type": "object",
        "properties": props,
        "required": list(props),
        "additionalProperties": False,
    }


def chat_body(body: dict[str, Any], settings: Settings, *, lang: Lang, seed: int) -> dict[str, Any]:
    """Body `/chat/completions` từ body kiểu Jev. Bỏ `nonce` khỏi state để prompt tất định (vLLM
    dùng lại prefix cache giữa các lần hỏi)."""
    state = {k: v for k, v in body["state"].items() if k != "nonce"}
    user = json.dumps({"state": state, "questions": body["questions"]}, ensure_ascii=False)
    return {
        "model": settings.judge_model,
        "messages": [
            {"role": "system", "content": SYSTEM[lang]},
            {"role": "user", "content": user},
        ],
        "temperature": settings.judge_temperature,
        "seed": seed,
        "max_tokens": settings.judge_max_tokens,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "judge_verdicts",
                "schema": verdict_schema(body["questions"]),
                "strict": True,
            },
        },
        **thinking_body("vllm", enabled=False),
    }


def to_jev_answers(
    verdicts: dict[str, Any], questions: dict[str, dict[str, Any]]
) -> dict[str, Any]:
    """Phán quyết cứng -> câu trả lời dạng Jev với xác suất 1/0. Giá trị sai kiểu thành `{}` để
    `_parse_answers` đưa id đó vào `unparsed`; id vắng mặt thì vẫn vắng (thiếu đơn vị)."""
    out: dict[str, Any] = {}
    for qid, q in questions.items():
        if qid not in verdicts:
            continue
        v = verdicts[qid]
        if q["type"] == "noul":
            out[qid] = {"noul": 1.0 if v else 0.0} if isinstance(v, bool) else {}
        elif q["type"] == "choice":
            ok = isinstance(v, str) and v in FAITH_OPTIONS
            out[qid] = {"probabilities": {o: float(o == v) for o in FAITH_OPTIONS}} if ok else {}
        else:
            ok = isinstance(v, int) and not isinstance(v, bool) and 0 <= v < LEVELS
            out[qid] = (
                {"probabilities": {str(k): float(k == v) for k in range(LEVELS)}} if ok else {}
            )
    return out


def ask_qwen(
    session: requests.Session,
    body: dict[str, Any],
    settings: Settings,
    *,
    lang: Lang,
    seed: int,
    sleep: Callable[[float], None],
) -> tuple[dict[str, Any] | None, str | None]:
    """Một lần hỏi Qwen; trả payload dạng Jev `{model, answers, usage, raw}` hoặc (None, lỗi)."""
    url = f"{settings.judge_base_url.rstrip('/')}/chat/completions"
    payload, err = post_json(
        session,
        url,
        chat_body(body, settings, lang=lang, seed=seed),
        api_key=settings.judge_api_key,
        timeout=settings.judge_timeout_s,
        sleep=sleep,
    )
    if payload is None:
        return None, err
    try:
        choice = payload["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return None, "phản hồi thiếu `choices[0].message.content`"
    if choice.get("finish_reason") == "length":
        return None, "đầu ra bị cắt vì JUDGE_MAX_TOKENS"
    try:
        verdicts = json.loads(content)
    except (TypeError, ValueError):
        return None, f"đầu ra không phải JSON: {str(content)[:200]}"
    if not isinstance(verdicts, dict):
        return None, "đầu ra không phải object JSON"
    usage = payload.get("usage")
    tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    return {
        "model": payload.get("model"),
        "answers": to_jev_answers(verdicts, body["questions"]),
        "usage": {"input_tokens": tokens},
        "raw": content,
    }, None
