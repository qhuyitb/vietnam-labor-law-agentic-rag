"""Chấm chất lượng câu trả lời bằng judge (deviation #79) và tính chỉ số kiểu RAGAS.

Câu hỏi và cách tính chỉ số ở đây dùng chung cho hai backend (`settings.judge_backend`):
`qwen` (mặc định từ 14/12, Qwen3-32B tự host, xem `qwen_judge.py`) và `jev` (TypeSafe Jev qua API,
giữ để chạy lại kết quả cũ). Phần dưới mô tả theo cách Jev nhận câu hỏi; Qwen nhận đúng các câu
hỏi đó và trả phán quyết cứng, đổi thành xác suất 1/0.

Jev là mô hình quyết định đóng: nhận một state JSON và nhiều câu hỏi có kiểu, trả về xác suất,
không sinh text. Mỗi câu hỏi là một phán đoán nguyên tử, phát biểu sao cho "cao = có"; đơn vị
được chấm (câu, đoạn) nằm ngay trong `instructions` của câu hỏi, không bắt mô hình tra theo id.

Các câu hỏi trên một state `{question, answer, reference_answer, passages, nonce}`:

| id | kiểu | đơn vị | chỉ số |
|---|---|---|---|
| `faith_NN` | Choice `supported`/`contradicted`/`not_addressed` | câu của `answer` | Faithfulness, tỉ lệ mâu thuẫn |
| `recall_NN` | Noul | câu của `reference_answer` | Context Recall |
| `prec_<key>` | Noul | đoạn `passages.<key>` | Context Precision (average precision) |
| `ac_prec_NN`, `ac_rec_NN` | Noul | câu của `answer` / `reference_answer` | Answer Correctness (F1) |
| `ac_conclusion`, `ac_no_contradiction` | Noul | cả câu trả lời | kết luận pháp lý, không mâu thuẫn |
| `correctness_level` | Score 5 mức | cả câu trả lời | phụ, so với người theo mức argmax |
| `relevancy` | Noul | cả câu trả lời | Answer Relevancy |

Không có đoạn ngữ cảnh thì không hỏi `faith_*`, `recall_*`, `prec_*`. Ngưỡng 0,5 cho mọi chỉ số
có/không, chốt trước khi xem nhãn. Đơn vị thiếu trong phản hồi bị bỏ khỏi phép tính, không coi là
0; chỉ số không còn đơn vị nào là None.

Lời câu hỏi Faithfulness phỏng theo rag-hallu-bench (mauroforlin/rag-hallu-bench, giấy phép MIT);
câu `ac_conclusion` theo cách viết của arXiv 2611.00505.

Cách dùng (Task 4 gọi từ CLI):
    judge_item(item, settings, session=requests.Session(), repeats=1)
"""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Callable
from itertools import combinations
from typing import Any, Literal

import requests
from pydantic import BaseModel

from lawrag.config import Settings
from lawrag.eval.judge_items import JudgeItem
from lawrag.eval.sentences import split_sentences

Lang = Literal["en", "vi"]

THRESHOLD = 0.5
UNCERTAIN_LOW, UNCERTAIN_HIGH = 0.3, 0.7
MAX_RETRIES = 3
MAX_RETRY_AFTER_S = 60.0
FAITH_OPTIONS = ("supported", "contradicted", "not_addressed")
LEVELS = 5

# Mẫu câu hỏi và mô tả tiêu chí. `{s}` là câu được chấm, `{key}` là khóa đoạn trong `passages`.
# Tiếng Anh là mặc định; tiếng Việt chỉ chạy ablation trên bộ có nhãn người (Task 5).
INSTRUCTIONS: dict[Lang, dict[str, str]] = {
    "en": {
        "faith": (
            "This sentence is part of `answer`, written to answer `question`: «{s}». Read it in "
            "the context of `question` and `answer`. How do `passages` relate to what this "
            "sentence asserts?"
        ),
        "faith_supported": "`passages` state or directly imply what this sentence asserts.",
        "faith_contradicted": "`passages` state something that conflicts with this sentence.",
        "faith_not_addressed": "`passages` neither support nor contradict this sentence.",
        "recall": "`passages` state this, which is part of `reference_answer`: «{s}»",
        "recall_true": "This information is stated in `passages`.",
        "recall_false": "This information is missing from `passages` or stated differently.",
        "prec": (
            "`passages.{key}` contains information needed to reach `reference_answer` for "
            "`question`."
        ),
        "prec_true": "This passage gives a provision, fact or number that `reference_answer` uses.",
        "prec_false": "This passage is not needed to reach `reference_answer`.",
        "ac_prec": "`reference_answer` supports this sentence of `answer`: «{s}»",
        "ac_prec_true": "`reference_answer` states or directly implies this sentence.",
        "ac_prec_false": "`reference_answer` does not state this sentence or says otherwise.",
        "ac_rec": "`answer` states this, which is part of `reference_answer`: «{s}»",
        "ac_rec_true": "`answer` states this information, possibly in other words.",
        "ac_rec_false": "`answer` omits this information or states it differently.",
        "ac_conclusion": "The legal conclusion of `answer` agrees with `reference_answer`.",
        "ac_conclusion_true": "Both reach the same legal conclusion.",
        "ac_conclusion_false": "The legal conclusions differ, or `answer` reaches none.",
        "ac_no_contradiction": "No fact in `answer` contradicts a fact in `reference_answer`.",
        "ac_no_contradiction_true": "Every fact in `answer` is compatible with `reference_answer`.",
        "ac_no_contradiction_false": (
            "At least one fact in `answer` conflicts with `reference_answer`."
        ),
        "correctness_level": (
            "How closely does `answer` match `reference_answer` in legal conclusion, numbers "
            "and conditions?"
        ),
        "level_0": (
            "The answer contradicts `reference_answer` or reaches a different legal conclusion."
        ),
        "level_1": (
            "Right topic, but the main conclusion, amount or condition differs from "
            "`reference_answer`."
        ),
        "level_2": (
            "Main conclusion matches, but an important condition, number or exception from "
            "`reference_answer` is missing or wrong."
        ),
        "level_3": "Matches `reference_answer` with only minor omissions.",
        "level_4": "Same legal conclusion, numbers and conditions as `reference_answer`.",
        "relevancy": "`answer` directly addresses `question`.",
        "relevancy_true": "`answer` responds to what `question` asks.",
        "relevancy_false": "`answer` is off-topic or evades `question`.",
    },
    "vi": {
        "faith": (
            "Câu này là một phần của `answer`, được viết để trả lời `question`: «{s}». Hãy đọc "
            "câu trong ngữ cảnh của `question` và `answer`. `passages` có quan hệ thế nào với "
            "điều câu này khẳng định?"
        ),
        "faith_supported": "`passages` nêu hoặc trực tiếp suy ra điều câu này khẳng định.",
        "faith_contradicted": "`passages` nêu điều mâu thuẫn với câu này.",
        "faith_not_addressed": "`passages` không ủng hộ cũng không mâu thuẫn với câu này.",
        "recall": "`passages` nêu điều này, là một phần của `reference_answer`: «{s}»",
        "recall_true": "Thông tin này có trong `passages`.",
        "recall_false": "Thông tin này không có trong `passages` hoặc được nêu khác đi.",
        "prec": (
            "`passages.{key}` chứa thông tin cần để đi đến `reference_answer` cho `question`."
        ),
        "prec_true": "Đoạn này cho một quy định, sự kiện hoặc con số mà `reference_answer` dùng.",
        "prec_false": "Không cần đoạn này để đi đến `reference_answer`.",
        "ac_prec": "`reference_answer` ủng hộ câu này của `answer`: «{s}»",
        "ac_prec_true": "`reference_answer` nêu hoặc trực tiếp suy ra câu này.",
        "ac_prec_false": "`reference_answer` không nêu câu này hoặc nói khác đi.",
        "ac_rec": "`answer` nêu điều này, là một phần của `reference_answer`: «{s}»",
        "ac_rec_true": "`answer` nêu thông tin này, có thể bằng lời khác.",
        "ac_rec_false": "`answer` bỏ sót thông tin này hoặc nêu khác đi.",
        "ac_conclusion": "Kết luận pháp lý của `answer` khớp với `reference_answer`.",
        "ac_conclusion_true": "Hai bên đi đến cùng một kết luận pháp lý.",
        "ac_conclusion_false": "Kết luận pháp lý khác nhau, hoặc `answer` không có kết luận.",
        "ac_no_contradiction": (
            "Không có thông tin nào trong `answer` mâu thuẫn với thông tin trong "
            "`reference_answer`."
        ),
        "ac_no_contradiction_true": "Mọi thông tin trong `answer` đều phù hợp với `reference_answer`.",
        "ac_no_contradiction_false": (
            "Có ít nhất một thông tin trong `answer` mâu thuẫn với `reference_answer`."
        ),
        "correctness_level": (
            "`answer` khớp với `reference_answer` tới mức nào về kết luận pháp lý, con số và "
            "điều kiện?"
        ),
        "level_0": (
            "Câu trả lời mâu thuẫn với `reference_answer` hoặc đi đến kết luận pháp lý khác."
        ),
        "level_1": (
            "Đúng chủ đề, nhưng kết luận chính, số tiền hoặc điều kiện khác với `reference_answer`."
        ),
        "level_2": (
            "Kết luận chính khớp, nhưng thiếu hoặc sai một điều kiện, con số hay ngoại lệ quan "
            "trọng của `reference_answer`."
        ),
        "level_3": "Khớp với `reference_answer`, chỉ thiếu vài chi tiết nhỏ.",
        "level_4": "Cùng kết luận pháp lý, con số và điều kiện như `reference_answer`.",
        "relevancy": "`answer` trả lời trực tiếp `question`.",
        "relevancy_true": "`answer` đáp đúng điều `question` hỏi.",
        "relevancy_false": "`answer` lạc đề hoặc né `question`.",
    },
}


class JevScores(BaseModel):
    """Kết quả chấm một câu. Chỉ số None là không có đơn vị để tính hoặc request lỗi, không phải 0."""

    faithfulness: float | None = None
    contradiction_rate: float | None = None
    context_recall: float | None = None
    context_precision: float | None = None
    answer_correctness: float | None = None
    ac_conclusion: float | None = None
    ac_no_contradiction: float | None = None
    correctness_level: int | None = None
    correctness_expected: float | None = None
    answer_relevancy: float | None = None
    unit_probs: dict[str, float] = {}
    uncertain_units: int = 0
    # Trung bình |p_i - p_j| giữa các cặp lần hỏi; None khi chỉ có một lần thành công
    instability: float | None = None
    # Số lần hỏi thành công được lấy trung bình
    repeats: int = 0
    model: str | None = None
    input_tokens: int = 0
    error: str | None = None


def _noul(text: str, tr: dict[str, str], kind: str) -> dict[str, Any]:
    return {
        "type": "noul",
        "instructions": text,
        "criteria": {"true": tr[f"{kind}_true"], "false": tr[f"{kind}_false"]},
    }


def build_request(
    item: JudgeItem, *, model: str, lang: Lang, nonce: str
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Dựng body request Jev và kế hoạch id câu hỏi theo nhóm chỉ số."""
    tr = INSTRUCTIONS[lang]
    answer_units = split_sentences(item.answer)
    reference_units = split_sentences(item.reference_answer)
    has_context = bool(item.passages)
    width = max(2, len(str(max(len(answer_units), len(reference_units), 1) - 1)))

    def qid(prefix: str, i: int) -> str:
        return f"{prefix}_{i:0{width}d}"

    questions: dict[str, dict[str, Any]] = {}
    plan: dict[str, list[str]] = {k: [] for k in ("faith", "recall", "prec", "ac_prec", "ac_rec")}
    if has_context:
        for i, s in enumerate(answer_units):
            questions[qid("faith", i)] = {
                "type": "choice",
                "instructions": tr["faith"].format(s=s),
                "criteria": {opt: tr[f"faith_{opt}"] for opt in FAITH_OPTIONS},
            }
            plan["faith"].append(qid("faith", i))
        for i, s in enumerate(reference_units):
            questions[qid("recall", i)] = _noul(tr["recall"].format(s=s), tr, "recall")
            plan["recall"].append(qid("recall", i))
        for key in item.passage_keys:
            questions[f"prec_{key}"] = _noul(tr["prec"].format(key=key), tr, "prec")
            plan["prec"].append(f"prec_{key}")
    for i, s in enumerate(answer_units):
        questions[qid("ac_prec", i)] = _noul(tr["ac_prec"].format(s=s), tr, "ac_prec")
        plan["ac_prec"].append(qid("ac_prec", i))
    for i, s in enumerate(reference_units):
        questions[qid("ac_rec", i)] = _noul(tr["ac_rec"].format(s=s), tr, "ac_rec")
        plan["ac_rec"].append(qid("ac_rec", i))
    for kind in ("ac_conclusion", "ac_no_contradiction"):
        questions[kind] = _noul(tr[kind], tr, kind)
    questions["correctness_level"] = {
        "type": "score",
        "instructions": tr["correctness_level"],
        "criteria": [tr[f"level_{k}"] for k in range(LEVELS)],
    }
    questions["relevancy"] = _noul(tr["relevancy"], tr, "relevancy")

    state = {
        "question": item.question,
        "answer": item.answer,
        "reference_answer": item.reference_answer,
        "passages": dict(zip(item.passage_keys, item.passages, strict=True)),
        "nonce": nonce,
    }
    return {"model": model, "state": state, "questions": questions}, plan


def _share(values: list[float]) -> float | None:
    """Tỉ lệ giá trị ≥ ngưỡng; danh sách rỗng là None."""
    if not values:
        return None
    return sum(v >= THRESHOLD for v in values) / len(values)


def metrics_from_probs(
    plan: dict[str, list[str]],
    probs: dict[str, float],
    correctness_probs: dict[str, float] | None,
) -> dict[str, float | None]:
    """Tính chỉ số từ xác suất từng đơn vị (đã lấy trung bình nếu hỏi nhiều lần). Hàm thuần."""
    faith = [q for q in plan["faith"] if f"{q}:supported" in probs]
    contra = [q for q in plan["faith"] if f"{q}:contradicted" in probs]
    prec = [probs[q] >= THRESHOLD for q in plan["prec"] if q in probs]

    context_precision: float | None = None
    if prec:
        relevant = sum(prec)
        hits, total = 0, 0.0
        for k, rel in enumerate(prec, start=1):
            if rel:
                hits += 1
                total += hits / k
        context_precision = total / relevant if relevant else 0.0

    p = _share([probs[q] for q in plan["ac_prec"] if q in probs])
    r = _share([probs[q] for q in plan["ac_rec"] if q in probs])
    answer_correctness: float | None = None
    if p is not None and r is not None:
        answer_correctness = 2 * p * r / (p + r) if p + r else 0.0

    level: int | None = None
    expected: float | None = None
    if correctness_probs:
        level = int(max(correctness_probs, key=lambda k: correctness_probs[k]))
        expected = sum(int(k) * v for k, v in correctness_probs.items()) / (LEVELS - 1)

    return {
        "faithfulness": _share([probs[f"{q}:supported"] for q in faith]),
        "contradiction_rate": _share([probs[f"{q}:contradicted"] for q in contra]),
        "context_recall": _share([probs[q] for q in plan["recall"] if q in probs]),
        "context_precision": context_precision,
        "answer_correctness": answer_correctness,
        "ac_conclusion": probs.get("ac_conclusion"),
        "ac_no_contradiction": probs.get("ac_no_contradiction"),
        "correctness_level": level,
        "correctness_expected": expected,
        "answer_relevancy": probs.get("relevancy"),
    }


def count_uncertain(probs: dict[str, float]) -> int:
    """Số đơn vị lưng chừng: xác suất Noul, hoặc P(`supported`) của Choice, trong [0,3; 0,7]."""
    return sum(
        UNCERTAIN_LOW <= v <= UNCERTAIN_HIGH
        for k, v in probs.items()
        if ":" not in k or k.endswith(":supported")
    )


def _prob(value: Any) -> float | None:
    """Xác suất hợp lệ: số thực hữu hạn trong [0, 1]; khác đi là None."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    value = float(value)
    return value if math.isfinite(value) and 0.0 <= value <= 1.0 else None


def _parse_answer(q_type: str, ans: Any) -> dict[str, float] | None:
    """Đọc một câu trả lời theo kiểu câu hỏi; sai hình dạng thì None."""
    if not isinstance(ans, dict):
        return None
    if q_type == "noul":
        p = _prob(ans.get("noul"))
        return None if p is None else {"": p}
    raw = ans.get("probabilities")
    if not isinstance(raw, dict) or not raw:
        return None
    if q_type == "choice":
        pairs = [(opt, raw.get(opt)) for opt in FAITH_OPTIONS]
    elif all(str(k).isdecimal() and int(k) < LEVELS for k in raw):
        pairs = [(str(int(k)), v) for k, v in raw.items()]
    else:
        return None
    out = {k: p for k, v in pairs if (p := _prob(v)) is not None}
    return out if len(out) == len(pairs) else None


def _parse_answers(
    answers: dict[str, Any], questions: dict[str, Any]
) -> tuple[dict[str, float], dict[str, float] | None, list[str]]:
    """Tách phản hồi thành xác suất từng khóa, phân phối mức của Score và các id đọc không được.

    Id vắng mặt là thiếu đơn vị (bỏ qua); id có mặt mà sai hình dạng thì vào danh sách
    `unparsed` để báo lỗi, không lặng lẽ bỏ.
    """
    probs: dict[str, float] = {}
    correctness: dict[str, float] | None = None
    unparsed: list[str] = []
    for qid, q in questions.items():
        if qid not in answers:
            continue
        parsed = _parse_answer(q["type"], answers[qid])
        if parsed is None:
            unparsed.append(qid)
        elif q["type"] == "noul":
            probs[qid] = parsed[""]
        elif q["type"] == "choice":
            probs.update({f"{qid}:{opt}": v for opt, v in parsed.items()})
        else:
            correctness = parsed
    return probs, correctness, unparsed


def _retry_after(header: Any, default: float) -> float:
    """Số giây chờ theo `Retry-After`, kẹp trong [0, 60]; không phải số (kể cả ngày HTTP) thì
    dùng backoff mặc định."""
    try:
        wait = float(header)
    except (TypeError, ValueError):
        return default
    if math.isnan(wait):
        return default
    return min(max(wait, 0.0), MAX_RETRY_AFTER_S)


def post_json(
    session: requests.Session,
    url: str,
    body: dict[str, Any],
    *,
    api_key: str,
    timeout: float,
    sleep: Callable[[float], None],
) -> tuple[dict[str, Any] | None, str | None]:
    """Gửi một request; retry 429/5xx và mọi lỗi `requests` tối đa 3 lần. Trả (payload, lỗi).

    Dùng chung cho Jev và Qwen judge (`qwen_judge.py`); payload là object JSON, chưa kiểm nội dung.
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    error = ""
    for attempt in range(MAX_RETRIES + 1):
        wait = float(2**attempt)
        try:
            resp = session.post(url, json=body, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            error = f"lỗi mạng: {type(exc).__name__}: {exc}"
        else:
            if resp.status_code == 200:
                try:
                    payload = resp.json()
                except ValueError:
                    return None, "phản hồi không phải JSON"
                if not isinstance(payload, dict):
                    return None, "phản hồi không phải object JSON"
                return payload, None
            error = f"HTTP {resp.status_code}: {resp.text[:200]}"
            if resp.status_code != 429 and resp.status_code < 500:
                return None, error
            wait = _retry_after(resp.headers.get("Retry-After"), wait)
        if attempt < MAX_RETRIES:
            sleep(wait)
    return None, error


def _ask_jev(
    session: requests.Session,
    body: dict[str, Any],
    settings: Settings,
    sleep: Callable[[float], None],
) -> tuple[dict[str, Any] | None, str | None]:
    url = f"{settings.jev_base_url.rstrip('/')}/systemone"
    payload, err = post_json(
        session,
        url,
        body,
        api_key=settings.typesafe_api_key,
        timeout=settings.jev_timeout_s,
        sleep=sleep,
    )
    if payload is not None and not isinstance(payload.get("answers"), dict):
        return None, "phản hồi thiếu `answers`"
    return payload, err


def ask_judge(
    session: requests.Session,
    body: dict[str, Any],
    settings: Settings,
    *,
    lang: Lang,
    seed: int,
    sleep: Callable[[float], None],
) -> tuple[dict[str, Any] | None, str | None]:
    """Một lần hỏi theo `settings.judge_backend`. Payload luôn có dạng của Jev:
    `{model, answers, usage: {input_tokens}}`, để phần đọc và tính chỉ số dùng chung."""
    if settings.judge_backend == "qwen":
        from lawrag.eval.qwen_judge import ask_qwen  # tránh import vòng

        return ask_qwen(session, body, settings, lang=lang, seed=seed, sleep=sleep)
    return _ask_jev(session, body, settings, sleep)


def judge_model_name(settings: Settings) -> str:
    return settings.judge_model if settings.judge_backend == "qwen" else settings.jev_model


def _instability(runs: list[dict[str, float]]) -> float | None:
    """Trung bình |p_i - p_j| trên mọi khóa và mọi cặp lần hỏi; None khi dưới hai lần."""
    diffs = [abs(a[k] - b[k]) for a, b in combinations(runs, 2) for k in a.keys() & b.keys()]
    return sum(diffs) / len(diffs) if diffs else None


def _mean_by_key(runs: list[dict[str, float]]) -> dict[str, float]:
    keys = dict.fromkeys(k for run in runs for k in run)
    return {k: sum(r[k] for r in runs if k in r) / sum(k in r for r in runs) for k in keys}


def judge_item(
    item: JudgeItem,
    settings: Settings,
    *,
    session: requests.Session,
    lang: Lang = "en",
    repeats: int = 1,
    sleep: Callable[[float], None] = time.sleep,
) -> JevScores:
    """Hỏi judge `repeats` lần, lấy trung bình xác suất rồi tính chỉ số.

    Jev: mỗi lần một `nonce` mới. Qwen: lần thứ i dùng seed `judge_seed + i`, phán quyết cứng
    thành xác suất 1/0 (`qwen_judge.py`). Lần hỏi lỗi bị bỏ, chỉ số tính từ các lần thành công;
    không lần nào thành công thì mọi chỉ số là None và `error` ghi lỗi cuối cùng. Câu trả lời có
    mặt mà sai hình dạng được ghi vào `error` dạng "unparsed: <id>, ...", chỉ số vẫn tính từ các
    đơn vị đọc được.
    """
    if repeats < 1:
        raise ValueError("repeats phải ≥ 1")
    if settings.judge_backend == "jev" and not settings.typesafe_api_key:
        raise ValueError("thiếu TYPESAFE_API_KEY")
    runs: list[dict[str, float]] = []
    level_runs: list[dict[str, float]] = []
    plan: dict[str, list[str]] = {}
    model: str | None = None
    input_tokens = 0
    error: str | None = None
    unparsed: dict[str, None] = {}
    for attempt in range(repeats):
        body, plan = build_request(
            item, model=judge_model_name(settings), lang=lang, nonce=uuid.uuid4().hex
        )
        payload, err = ask_judge(
            session, body, settings, lang=lang, seed=settings.judge_seed + attempt, sleep=sleep
        )
        if payload is None:
            error = err
            continue
        probs, correctness, bad = _parse_answers(payload["answers"], body["questions"])
        unparsed.update(dict.fromkeys(bad))
        runs.append(probs)
        if correctness:
            level_runs.append(correctness)
        if isinstance(payload.get("model"), str):
            model = payload["model"]
        usage = payload.get("usage")
        tokens = usage.get("input_tokens") if isinstance(usage, dict) else None
        if isinstance(tokens, int) and not isinstance(tokens, bool):
            input_tokens += tokens

    if not runs:
        return JevScores(error=error, model=model, repeats=0)
    probs = _mean_by_key(runs)
    correctness_probs = _mean_by_key(level_runs) if level_runs else None
    return JevScores(
        **metrics_from_probs(plan, probs, correctness_probs),
        unit_probs=probs,
        uncertain_units=count_uncertain(probs),
        instability=_instability(runs),
        repeats=len(runs),
        model=model,
        input_tokens=input_tokens,
        error=f"unparsed: {', '.join(unparsed)}" if unparsed else None,
    )
