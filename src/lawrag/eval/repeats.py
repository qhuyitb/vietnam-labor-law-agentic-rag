"""Đo lặp trên tập câu cân bằng: trung bình ± độ lệch chuẩn giữa các lượt chạy (deviation #97).

Tập câu lấy từ `data/testset/balanced_split.json` (mỗi nhóm bằng nhau, chọn ngẫu nhiên một lần bằng
seed cố định, không dựa vào kết quả chấm). Mỗi `--run NHÃN=file1.jsonl[,file2.jsonl]` là một lượt; lặp
lại cùng nhãn là các lượt của cùng cấu hình, xếp theo cùng thứ tự seed. Nhãn đầu tiên là mốc so sánh:
lượt thứ i của cấu hình khác so theo cặp câu với lượt thứ i của mốc (McNemar chính xác).

Độ lệch chuẩn giữa các lượt (mẫu, ddof=1) đo nhiễu của mô hình. Khoảng tin cậy bootstrap lấy lại mẫu
theo câu, trên điểm trung bình của từng câu qua các lượt, đo độ bất định do chọn câu hỏi. Câu thiếu
hoặc lỗi trong một lượt là lỗi dừng, không bỏ qua: các lượt phải cùng một tập câu mới so được. Cấu hình
chỉ chạy nhóm 5 thì được chấm và so trên nhóm 5. Tập câu khác (ví dụ `multihop_split.json`) chọn bằng
`--split-file`.

Bảng theo node đặt agent tích hợp đủ cạnh từng ablation và RAG truyền thống: `đủ căn cứ` và `route
đúng` cho Adaptive RAG, `CRAG cứu được` (câu vòng đầu chấm chưa đúng, truy xuất lại rồi cuối cùng
đúng), `Self-RAG sinh lại → đúng`. Ba độ đo sau đọc vết `grade_log`, `critique`, `critique_rounds`
mà `run_baseline` đã ghi; cấu hình không có node đó thì ô là `–`.

Phần kích hoạt theo vết đếm trên mọi câu × mọi lượt: CRAG kích hoạt (có vòng chấm chưa đúng rồi truy
xuất lại) và Self-RAG kích hoạt (sinh lại, hoặc truy xuất lại sau một lần chấm correct), tỷ lệ cuối
cùng đúng, so cặp với cấu hình chỉ bỏ node đó trên câu kích hoạt và trên câu gắn nhãn `crag`,
`self-rag` ở trường `techniques` của tập chia (nếu có). Run không ghi bản nháp đầu, nên không so được
bản cuối với bản nháp đầu.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

from lawrag.eval.citation_eval import RunRow, _gold_key, number_review_needed, read_run_rows
from lawrag.eval.compare_runs import (
    METRICS,
    Metric,
    composite_score,
    paired_p_value,
    question_kind,
)
from lawrag.eval.cv import GROUPS, bootstrap_mean_ci, default_questions
from lawrag.eval.testset import GROUP_NAMES, Question, read_questions

DEFAULT_SPLIT = "data/testset/balanced_split.json"
COMPOSITE = next(m for m in METRICS if m.key == "composite")
FULL_BASIS = next(m for m in METRICS if m.key == "full_basis")
ROUTE = next(m for m in METRICS if m.key == "route")
# Nhóm có câu nhiều nhãn (nhiều bước, hiệu lực, tính toán): báo `đủ căn cứ` riêng từng nhóm
FULL_BASIS_GROUPS = ("2", "3", "5")
# Cờ cấu hình agent trong `config` của dòng run -> tên thành phần; thiếu khóa là đang bật
AGENT_PARTS = (
    ("adaptive_enabled", "Adaptive"),
    ("crag_enabled", "CRAG"),
    ("self_critique_enabled", "Self-RAG"),
    ("multihop_enabled", "multi-hop"),
    ("calculate_enabled", "calculate"),
    ("formula_cards_enabled", "thẻ công thức"),
)
SHOWN_PARTS = ("Adaptive", "CRAG", "Self-RAG", "calculate")
NON_AGENT = {
    "baseline": "RAG truyền thống: hybrid + rerank, một lần",
    "semantic": "RAG truyền thống: chỉ semantic, một lần",
    "no-rag": "LLM không RAG",
}

Scores = dict[str, float]
# (tử, mẫu) của một độ đo theo node trên một lượt; None là lượt không có vết của node đó
Count = tuple[int, int] | None


def run_scores(rows: list[RunRow], questions: dict[str, Question], metric: Metric) -> Scores:
    """id câu -> điểm của một lượt; lượt phải phủ đủ tập câu, hoặc đủ riêng nhóm 5."""
    ok = {r.id: r for r in rows if r.id in questions and not r.error and r.outcome}
    if set(ok) not in (set(questions), {i for i, q in questions.items() if q.group == 5}):
        missing = sorted(set(questions) - set(ok))
        raise ValueError(f"lượt chạy thiếu {len(missing)} câu: {', '.join(missing[:5])}")
    # Câu được viết lại mà giữ id: run cũ mang nhãn cũ, chấm theo nhãn mới sẽ sai mà không ai biết
    stale = sorted(
        qid
        for qid, row in ok.items()
        if sorted(_gold_key(g) for g in row.gold)
        != sorted(_gold_key(g) for g in questions[qid].gold)
        or row.numeric_answer != questions[qid].numeric_answer
    )
    if stale:
        raise ValueError(
            f"{len(stale)} câu có nhãn trong run khác testset hiện tại, phải chạy lại: "
            f"{', '.join(stale[:5])}"
        )
    out: Scores = {}
    for qid, row in ok.items():
        if question_kind(questions[qid]) in metric.kinds:
            score = metric.score(row, questions[qid])
            if score is not None:
                out[qid] = score
    return out


def _ok_rows(rows: list[RunRow], questions: dict[str, Question]) -> list[tuple[RunRow, Question]]:
    return [(r, questions[r.id]) for r in rows if r.id in questions and not r.error and r.outcome]


def crag_counts(rows: list[RunRow], questions: dict[str, Question]) -> tuple[int, int, int] | None:
    """CRAG trên một lượt: (số câu vòng đầu `grade_context` chưa "correct", trong đó số câu có truy
    xuất lại, trong đó số câu cuối cùng đúng tổng hợp). None nếu lượt không có `grade_log`."""
    ok = _ok_rows(rows, questions)
    if not any(r.grade_log for r, _ in ok):
        return None
    weak = [
        (r, q) for r, q in ok if r.grade_log and r.grade_log[0].get("retrieval_eval") != "correct"
    ]
    again = [(r, q) for r, q in weak if len(r.grade_log) >= 2]
    return len(weak), len(again), sum(int(composite_score(r, q)) for r, q in again)


def selfrag_counts(rows: list[RunRow], questions: dict[str, Question]) -> Count:
    """Self-RAG trên một lượt: (số câu cuối cùng đúng tổng hợp, số câu self_critique bắt sinh lại).
    None nếu lượt không chạy self_critique (không có `critique`)."""
    ok = _ok_rows(rows, questions)
    if not any(r.critique is not None or r.critique_rounds for r, _ in ok):
        return None
    regen = [(r, q) for r, q in ok if r.critique_rounds > 0]
    return sum(int(composite_score(r, q)) for r, q in regen), len(regen)


def crag_activated(row: RunRow) -> bool:
    """CRAG kích hoạt: một vòng `grade_context` chấm chưa "correct" (incorrect hay ambiguous) và
    sau đó có thêm vòng truy xuất (mục `grade_log` kế tiếp)."""
    return any(g.get("retrieval_eval") != "correct" for g in row.grade_log[:-1])


def selfrag_activated(row: RunRow) -> bool:
    """Self-RAG kích hoạt: self_critique bắt sinh lại (`critique_rounds` > 0) hoặc gửi câu đi truy
    xuất lại. Vòng truy xuất sau một lần `grade_context` chấm "correct" chỉ có thể do self_critique
    (ngữ cảnh đủ thì graph đi generate, chỉ self_critique đưa về expand_or_rewrite)."""
    return row.critique_rounds > 0 or any(
        g.get("retrieval_eval") == "correct" for g in row.grade_log[:-1]
    )


def _agent_flag(rows: list[RunRow], key: str) -> bool | None:
    """Cờ `key` của cấu hình agent đọc từ `config` (thiếu khóa là bật); None nếu không phải agent."""
    config = next((r.config for r in rows if isinstance(r.config, dict)), None) or {}
    if config.get("graph") != "agent":
        return None
    return config.get(key, True) is not False


def _rate(hit: int, total: int) -> str:
    return f"{100 * hit / total:.1f} ({hit}/{total})" if total else "0 câu"


def _pair_cell(ref: list[Scores], other: list[Scores], ids: list[set[str]]) -> str:
    """`thắng / thua / hòa | p` cộng qua các lượt ghép theo thứ tự (lượt thứ i với lượt thứ i), mỗi
    lượt chỉ trên tập `ids[i]` (thiếu thì dùng tập cuối) mà cả hai cùng có điểm."""
    wins = losses = ties = 0
    for n, (a, b) in enumerate(zip(ref, other, strict=False)):
        for i in ids[min(n, len(ids) - 1)] & set(a) & set(b):
            wins += a[i] > b[i]
            losses += a[i] < b[i]
            ties += a[i] == b[i]
    p = paired_p_value(wins, losses)
    return f"{wins} / {losses} / {ties} | {'< 0,001' if p < 0.001 else f'{p:.3f}'}"


# (khóa, tên node, nhãn kỹ thuật trong tập chia, cờ cấu hình)
TRIGGER_NODES = (
    ("crag", "CRAG", "crag", "crag_enabled"),
    ("selfrag", "Self-RAG", "self-rag", "self_critique_enabled"),
)


def _ablation_of(runs: dict[str, list[list[RunRow]]], flag: str) -> str | None:
    """Nhãn cấu hình agent chỉ tắt cờ `flag` (các node CRAG, Self-RAG khác vẫn bật)."""
    for label, rs in runs.items():
        flags = {f: _agent_flag(rs[0], f) for _, _, _, f in TRIGGER_NODES}
        if flags[flag] is False and all(v for f, v in flags.items() if f != flag):
            return label
    return None


def _trigger_section(
    runs: dict[str, list[list[RunRow]]],
    questions: dict[str, Question],
    composite: dict[str, list[Scores]],
    reference: str,
    techniques: dict[str, list[str]] | None,
) -> list[str]:
    """Kích hoạt CRAG, Self-RAG theo vết trên mọi câu × mọi lượt, so với bản bỏ node trên cùng câu,
    và so cặp trên câu gắn nhãn kỹ thuật của tập chia."""
    lines = [
        "",
        "## Kích hoạt CRAG và Self-RAG theo vết (mọi câu × mọi lượt)",
        "",
        "Đếm trên mọi câu của mọi lượt, không chỉ câu gắn nhãn. `CRAG kích hoạt`: có vòng "
        "`grade_context` chấm chưa đúng rồi truy xuất lại. `Self-RAG kích hoạt`: self_critique bắt "
        "sinh lại hoặc gửi đi truy xuất lại (vòng truy xuất sau một lần chấm correct). `→ đúng`: tỷ "
        "lệ câu kích hoạt mà câu trả lời cuối đúng tổng hợp. Run không ghi bản nháp đầu nên không đo "
        "được bản cuối có tốt hơn bản nháp đầu không; thay vào đó so với cấu hình bỏ node đó trên "
        "cùng câu, cùng thứ tự lượt.",
        "",
        "| Cấu hình | câu × lượt | CRAG kích hoạt | CRAG → đúng | Self-RAG kích hoạt "
        "| sinh lại / truy xuất lại | Self-RAG → đúng |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    activated: dict[str, list[set[str]]] = {}
    for label, rs in runs.items():
        crag_on = _agent_flag(rs[0], "crag_enabled")
        self_on = _agent_flag(rs[0], "self_critique_enabled")
        if crag_on is None:
            continue
        rows = [(n, r) for n, run in enumerate(rs) for r, _ in _ok_rows(run, questions)]
        hits = {
            "crag": [(n, r) for n, r in rows if crag_activated(r)],
            "selfrag": [(n, r) for n, r in rows if selfrag_activated(r)],
        }
        right = {
            key: sum(int(composite[label][n].get(r.id, 0)) for n, r in found)
            for key, found in hits.items()
        }
        regen = sum(r.critique_rounds > 0 for _, r in rows)
        if label == reference:
            activated = {
                key: [{r.id for n, r in found if n == k} for k in range(len(rs))]
                for key, found in hits.items()
            }
        crag_cells = (
            [_rate(len(hits["crag"]), len(rows)), _rate(right["crag"], len(hits["crag"]))]
            if crag_on
            else ["–", "–"]
        )
        self_cells = (
            [
                _rate(len(hits["selfrag"]), len(rows)),
                f"{regen} / {len(hits['selfrag']) - regen}",
                _rate(right["selfrag"], len(hits["selfrag"])),
            ]
            if self_on
            else ["–", "–", "–"]
        )
        lines.append(f"| {label} | {len(rows)} | {' | '.join(crag_cells + self_cells)} |")
    pairs: list[str] = []
    for key, name, tag, flag in TRIGGER_NODES:
        other = _ablation_of(runs, flag)
        if other is None:
            continue
        ref, abl = composite[reference], composite[other]
        if activated.get(key):
            pairs.append(
                f"| câu {name} kích hoạt ở {reference} | {other} "
                f"| {_pair_cell(ref, abl, activated[key])} |"
            )
        if techniques:
            tagged = {i for i in questions if tag in techniques.get(i, [])}
            pairs.append(
                f"| câu gắn nhãn {tag} ({len(tagged)}) | {other} | {_pair_cell(ref, abl, [tagged])} |"
            )
    if pairs:
        lines += [
            "",
            f"So cặp {reference} với cấu hình bỏ từng node, cộng qua các lượt ghép theo thứ tự "
            f"(lượt thứ i với lượt thứ i). Thắng là câu {reference} đúng mà bản bỏ node sai; p là "
            "McNemar chính xác hai phía, chưa hiệu chỉnh cho nhiều phép so.",
            "",
            "| Tập câu | So với | thắng / thua / hòa | p |",
            "|---|---|---:|---:|",
            *pairs,
        ]
    return lines


def components(rows: list[RunRow]) -> str:
    """Thành phần của cấu hình đọc từ `config` của dòng run: agent đủ hay bỏ gì, hay RAG truyền thống."""
    config = next((r.config for r in rows if isinstance(r.config, dict)), None) or {}
    graph = config.get("graph")
    if graph != "agent":
        return NON_AGENT.get(str(graph), "–")
    off = [name for key, name in AGENT_PARTS if config.get(key, True) is False]
    if not off:
        return "Agent: " + " + ".join(SHOWN_PARTS)
    return "Agent bỏ " + ", ".join(off)


def _count_cell(counts: list[Count]) -> str:
    """Ô tỷ lệ tử/mẫu: một lượt `x (k/n)`, nhiều lượt `trung bình ± std (Σk/Σn)`."""
    present = [c for c in counts if c is not None]
    if not present:
        return "–"
    hit, total = sum(k for k, _ in present), sum(n for _, n in present)
    rates = [100 * k / n for k, n in present if n]
    if not rates:
        return "0 câu"
    text = f"{statistics.fmean(rates):.1f}"
    if len(rates) > 1:
        text += f" ± {statistics.stdev(rates):.1f}"
    return f"{text} ({hit}/{total})"


def _cell(runs: list[Scores], ids: list[str]) -> str:
    """Ô của một cấu hình trên tập `ids`: một lượt thì chỉ tỷ lệ, nhiều lượt thì kèm ± std."""
    if not ids or any(i not in runs[0] for i in ids):
        return "–"
    means = [100 * statistics.fmean(run[i] for i in ids) for run in runs]
    text = f"{statistics.fmean(means):.1f}"
    return text if len(means) == 1 else f"{text} ± {statistics.stdev(means):.1f}"


def _node_section(
    runs: dict[str, list[list[RunRow]]],
    questions: dict[str, Question],
    scores: dict[str, dict[str, list[Scores]]],
    reference: str,
) -> list[str]:
    """Bảng theo node: mỗi cấu hình một dòng, cột là phần việc của Adaptive RAG, CRAG, Self-RAG."""
    full_ids = list(scores[FULL_BASIS.key][reference][0])
    route_ids = list(scores[ROUTE.key][reference][0])
    group_ids = {
        g: [i for i in full_ids if str(questions[i].group) == g] for g in FULL_BASIS_GROUPS
    }
    all_ids = list(scores[COMPOSITE.key][reference][0])
    heads = [f"đủ căn cứ nhóm {g} ({len(ids)})" for g, ids in group_ids.items()]
    lines = [
        "",
        "## Theo node: Adaptive RAG, CRAG, Self-RAG (%)",
        "",
        "Agent tích hợp cả ba hướng; mỗi dòng ablation bỏ một thành phần; RAG truyền thống truy xuất "
        "một lần rồi sinh, không có node nào trong ba hướng. `đủ căn cứ` (Adaptive RAG: tách câu "
        "con, tổng hợp nhiều căn cứ) chấm câu có từ hai nhãn: trả lời và mọi nhãn đều có trích dẫn "
        "trúng. `route đúng` (Adaptive RAG: phân loại câu hỏi) chỉ có ở cấu hình có route. "
        "`CRAG cứu được`: trong các câu vòng đầu `grade_context` chấm chưa đúng (incorrect hay "
        "ambiguous) và có truy xuất lại, tỷ lệ câu cuối cùng đúng tổng hợp. `Self-RAG sinh lại → "
        "đúng`: trong các câu self_critique bắt sinh lại, tỷ lệ câu cuối cùng đúng tổng hợp. Ngoặc là "
        "tử/mẫu cộng qua các lượt; `–` là cấu hình không có node đó (hoặc run cũ không ghi vết).",
        "",
        f"| Cấu hình | Thành phần | đúng tổng hợp | {' | '.join(heads)} "
        f"| đủ căn cứ, mọi câu nhiều nhãn ({len(full_ids)}) | route đúng | CRAG cứu được "
        "| Self-RAG sinh lại → đúng |",
        "|---|---|" + "---:|" * (len(heads) + 5),
    ]
    triggered: list[str] = []
    for label, rs in runs.items():
        full = scores[FULL_BASIS.key][label]
        crag = [crag_counts(r, questions) for r in rs]
        cells = [
            _cell(scores[COMPOSITE.key][label], all_ids),
            *(_cell(full, ids) for ids in group_ids.values()),
            _cell(full, full_ids),
            _cell(scores[ROUTE.key][label], route_ids),
            _count_cell([None if c is None else (c[2], c[1]) for c in crag]),
            _count_cell([selfrag_counts(r, questions) for r in rs]),
        ]
        lines.append(f"| {label} | {components(rs[0])} | {' | '.join(cells)} |")
        present = [c for c in crag if c is not None]
        if present:
            triggered.append(
                f"{label} {sum(c[0] for c in present)} câu vòng đầu chưa đúng, "
                f"{sum(c[1] for c in present)} câu truy xuất lại"
            )
    if triggered:
        lines += ["", "CRAG cộng qua các lượt: " + "; ".join(triggered) + "."]
    review = {
        label: sorted(
            {
                r.id
                for rows in rs
                for r in rows
                if r.id in questions and number_review_needed(r, questions[r.id])
            }
        )
        for label, rs in runs.items()
    }
    flagged = [f"{label}: {', '.join(ids)}" for label, ids in review.items() if ids]
    lines += [
        "",
        "Số đúng nhưng câu trả lời nêu từ hai giá trị cùng đơn vị đáp án, cần xem tay: "
        + ("; ".join(flagged) if flagged else "không")
        + ".",
    ]
    return lines


def render(
    runs: dict[str, list[list[RunRow]]],
    questions: dict[str, Question],
    techniques: dict[str, list[str]] | None = None,
) -> str:
    """Báo cáo Markdown: đúng tổng hợp theo nhóm, theo node, kích hoạt CRAG/Self-RAG, các độ đo
    khác, từng lượt, so cặp với mốc. `techniques` (id câu -> nhãn kỹ thuật của tập chia) thêm phần
    so cặp trên câu gắn nhãn crag, self-rag."""
    scores = {
        m.key: {label: [run_scores(r, questions, m) for r in rs] for label, rs in runs.items()}
        for m in METRICS
    }
    composite = scores[COMPOSITE.key]
    by_group = {
        g: [i for i, q in questions.items() if g == "all" or str(q.group) == g] for g in GROUPS
    }
    heads = [
        f"{'Tất cả' if g == 'all' else f'{g}. {GROUP_NAMES[int(g)]}'} ({len(ids)})"
        for g, ids in by_group.items()
    ]
    lines = [
        "## Đúng tổng hợp (%)",
        "",
        "Trung bình ± độ lệch chuẩn giữa các lượt; cấu hình chạy một lượt thì chỉ có tỷ lệ. KTC 95% là "
        "bootstrap theo câu (10.000 lần) trên điểm trung bình của từng câu qua các lượt. Câu ngoài "
        "phạm vi và câu không căn cứ tính đúng khi không trả lời (từ chối, không đủ căn cứ hay hỏi "
        "lại), cùng một luật cho mọi cấu hình (deviation #98); số đúng chỉ nhận số có đơn vị đáp án.",
        "",
        f"| Cấu hình | Thành phần | Số lượt | {' | '.join(heads)} | KTC 95% |",
        "|---|---|---:|" + "---:|" * (len(heads) + 1),
    ]
    for label, rs in composite.items():
        low, high = bootstrap_mean_ci([statistics.fmean(r[i] for r in rs) for i in rs[0]])
        cells = " | ".join(_cell(rs, ids) for ids in by_group.values())
        lines.append(
            f"| {label} | {components(runs[label][0])} | {len(rs)} | {cells} "
            f"| {100 * low:.1f}–{100 * high:.1f} |"
        )
    reference, ref_runs = next(iter(composite.items()))
    lines += _node_section(runs, questions, scores, reference)
    lines += _trigger_section(runs, questions, composite, reference, techniques)
    others = [m for m in METRICS if m not in (COMPOSITE, FULL_BASIS, ROUTE)]
    lines += [
        "",
        "## Độ đo khác (%)",
        "",
        f"| Cấu hình | {' | '.join(m.label for m in others)} |",
        "|---|" + "---:|" * len(others),
    ]
    for label in runs:
        cells = [_cell(scores[m.key][label], list(scores[m.key][reference][0])) for m in others]
        lines.append(f"| {label} | {' | '.join(cells)} |")
    lines += [
        "",
        "## Từng lượt (đúng tổng hợp, số câu đúng)",
        "",
        "| Cấu hình | Các lượt |",
        "|---|---|",
    ]
    for label, rs in composite.items():
        counts = ", ".join(f"{sum(r.values()):.0f}/{len(r)}" for r in rs)
        lines.append(f"| {label} | {counts} |")
    lines += [
        "",
        f"## So theo cặp câu với {reference}",
        "",
        f"Lượt thứ i so với lượt thứ i của {reference}, trên các câu cả hai cùng chạy. Thắng là câu "
        f"{reference} đúng mà cấu hình kia sai. p là McNemar chính xác hai phía, chưa hiệu chỉnh cho "
        "nhiều phép so.",
        "",
        f"| Cấu hình | Lượt | {reference} thắng / thua / hòa | p |",
        "|---|---:|---:|---:|",
    ]
    for label, rs in list(composite.items())[1:]:
        for n, (a, b) in enumerate(zip(ref_runs, rs, strict=False), 1):
            wins = sum(a[i] > b[i] for i in b)
            losses = sum(a[i] < b[i] for i in b)
            p = paired_p_value(wins, losses)
            shown = "< 0,001" if p < 0.001 else f"{p:.3f}"
            lines.append(
                f"| {label} | {n} | {wins} / {losses} / {len(b) - wins - losses} | {shown} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    """CLI: `make eval-repeats ARGS="--run agent=... --run agent=... --run cs=..."`."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--questions", nargs="*", default=None, help="mặc định như eval-cv")
    parser.add_argument("--split-file", type=Path, default=Path(DEFAULT_SPLIT))
    parser.add_argument("--set", choices=["dev", "test", "all"], default="test", dest="subset")
    parser.add_argument("--run", action="append", required=True, help="NHÃN=file1.jsonl[,file2]")
    parser.add_argument("--out", type=Path, help="file Markdown; trống thì in ra màn hình")
    args = parser.parse_args(argv)

    questions = {
        q.id: q
        for path in args.questions or default_questions()
        for q in read_questions(Path(path))
    }
    split = json.loads(args.split_file.read_text(encoding="utf-8"))
    if args.subset != "all":
        questions = {i: questions[i] for i in split[args.subset]}
    runs: dict[str, list[list[RunRow]]] = {}
    for spec in args.run:
        label, _, files = spec.partition("=")
        rows = [r for f in files.split(",") for r in read_run_rows(Path(f))]
        runs.setdefault(label, []).append(rows)
    try:
        report = render(runs, questions, split.get("techniques"))
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.out:
        args.out.write_text(report, encoding="utf-8")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
