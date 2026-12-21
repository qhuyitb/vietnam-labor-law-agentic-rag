"""Test CLI chấm câu trả lời bằng Jev: chạy tiếp, tóm tắt, so sánh (judge_item được giả, không mạng)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lawrag.config import Settings
from lawrag.eval import answer_eval
from lawrag.eval.answer_eval import main, pending, read_scored, summarise
from lawrag.eval.jev_judge import JevScores
from lawrag.eval.judge_items import JudgeItem, SkippedRow


def make_item(qid: str, group: int = 1) -> JudgeItem:
    return JudgeItem(
        id=qid,
        group=group,
        split="dev",
        question="Hỏi?",
        answer="Trả lời.",
        reference_answer="Đáp án.",
        passages=["p"],
        passage_ids=["d:1"],
        passage_keys=["p_d1"],
        context_source="chunks",
        context_truncated=False,
        log_mismatch=0,
    )


def good(faith: float | None = 1.0, **kw) -> JevScores:
    return JevScores(faithfulness=faith, repeats=1, model="jev-1.14.0", input_tokens=100, **kw)


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Run giả, hai item, settings có key; trả hàm chạy `main` và danh sách lệnh gọi judge."""
    run = tmp_path / "run-x.jsonl"
    run.write_text('{"id": "a"}\n', encoding="utf-8")
    out_dir = tmp_path / "out"
    items = [make_item("a", 1), make_item("b", 2)]
    skipped = [SkippedRow(id="c", reason="not_answered")]
    monkeypatch.setattr(answer_eval, "build_items", lambda *a, **k: (items, skipped))
    monkeypatch.setattr(answer_eval, "run_config", lambda p: {"k": 1})
    monkeypatch.setattr(
        answer_eval,
        "get_settings",
        lambda: Settings(_env_file=None, judge_backend="jev", typesafe_api_key="key"),
    )
    calls: list[tuple[str, int]] = []

    def run_cli(*args: str) -> int:
        questions = tmp_path / "q.jsonl"
        questions.touch()
        chunks = tmp_path / "c.jsonl"
        chunks.touch()
        return main(
            [args[0], "--file", str(run), "--questions", str(questions), "--chunks", str(chunks),
             "--out-dir", str(out_dir), *args[1:]]
        )  # fmt: skip

    return run, out_dir, calls, run_cli


def scored_path(run: Path, out_dir: Path) -> Path:
    return out_dir / f"{run.stem}.jev-en.jsonl"


def test_score_writes_rows_and_summary(env, monkeypatch):
    run, out_dir, calls, run_cli = env

    def fake(item, settings, *, session, lang, repeats):
        calls.append((item.id, repeats))
        return good()

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    assert run_cli("score") == 0
    rows = [json.loads(x) for x in scored_path(run, out_dir).read_text().splitlines()]
    assert [r["id"] for r in rows] == ["a", "b"]
    assert rows[0]["attempt"] == 1 and rows[0]["scores"]["faithfulness"] == 1.0
    assert rows[0]["run_config"] == {"k": 1} and rows[0]["lang"] == "en"
    assert {"group", "model", "error", "context_source", "log_mismatch", "run_file"} <= rows[
        0
    ].keys()
    md = (out_dir / f"{run.stem}.jev-en.md").read_text()
    assert "2/2" in md


def test_rerun_skips_scored_and_retries_errors(env, monkeypatch):
    run, out_dir, calls, run_cli = env
    results = {"a": [good()], "b": [JevScores(error="HTTP 500"), good()]}

    def fake(item, settings, *, session, lang, repeats):
        calls.append((item.id, repeats))
        return results[item.id].pop(0)

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    run_cli("score")
    run_cli("score")
    assert [c[0] for c in calls] == ["a", "b", "b"]
    last = read_scored(scored_path(run, out_dir))
    assert last["b"]["attempt"] == 2 and last["b"]["error"] is None


def test_item_failing_three_times_is_not_retried_again(env, monkeypatch):
    run, out_dir, calls, run_cli = env

    def fake(item, settings, *, session, lang, repeats):
        calls.append((item.id, repeats))
        return good() if item.id == "a" else JevScores(error="HTTP 500")

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    for _ in range(5):
        run_cli("score")
    assert [c[0] for c in calls].count("b") == 3
    assert read_scored(scored_path(run, out_dir))["b"]["attempt"] == 3


def test_duplicate_attempts_counted_once(tmp_path):
    path = tmp_path / "s.jsonl"
    rows = [
        {"id": "a", "group": 1, "attempt": 1, "error": "x", "scores": {"faithfulness": None}},
        {
            "id": "a",
            "group": 1,
            "attempt": 2,
            "error": None,
            "scores": {"repeats": 1, "faithfulness": 0.5},
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    scored = read_scored(path)
    assert len(scored) == 1 and scored["a"]["attempt"] == 2
    result = summarise(scored, [make_item("a")], [])
    assert result["overall"]["attempted"] == 1
    assert result["overall"]["metrics"]["faithfulness"]["mean"] == 0.5


def test_pending_error_free_partial_row_is_scored():
    items = [make_item("a")]
    row = {"id": "a", "attempt": 1, "error": None, "scores": {"faithfulness": None}}
    assert pending(items, {"a": row}) == []
    assert pending(items, {"a": row | {"error": "unparsed: x"}}) == items
    assert pending(items, {"a": row | {"error": "x", "attempt": 3}}) == []


def row_of(qid: str, group: int, value: float | None) -> dict:
    return {
        "id": qid, "group": group, "attempt": 1, "error": None,
        "scores": {"repeats": 1, "faithfulness": value, "instability": 0.1, "input_tokens": 10},
    }  # fmt: skip


def test_summary_counts_valid_over_attempted_and_ignores_none():
    vals = {"a": 0.5, "b": None, "c": 1.0}
    scored = {k: row_of(k, 1, v) for k, v in vals.items()}
    result = summarise(scored, [make_item(k) for k in vals], [SkippedRow(id="z", reason="group_4")])
    stat = result["groups"][1]["metrics"]["faithfulness"]
    assert stat == {"mean": 0.75, "valid": 2}
    assert result["groups"][1]["attempted"] == 3
    assert result["overall"]["input_tokens"] == 30
    assert result["skipped"] == {"group_4": 1}


def test_group5_recall_and_correctness_are_not_applicable():
    # Đáp án nhóm 5 là con số tự tính: không có nguyên văn trong điều luật, nên context_recall
    # và answer_correctness không đo được; tổng chỉ lấy các nhóm khác
    def row(qid: str, group: int, value: float) -> dict:
        return {
            "id": qid, "group": group, "attempt": 1, "error": None,
            "scores": {"repeats": 1, "context_recall": value, "answer_correctness": value,
                       "faithfulness": value, "input_tokens": 10},
        }  # fmt: skip

    scored = {"a": row("a", 1, 1.0), "b": row("b", 5, 0.0)}
    result = summarise(scored, [make_item("a", 1), make_item("b", 5)], [])
    for name in ("context_recall", "answer_correctness"):
        assert result["groups"][5]["metrics"][name] == {"mean": None, "valid": 0}
        assert result["overall"]["metrics"][name] == {"mean": 1.0, "valid": 1}
    assert result["overall"]["metrics"]["faithfulness"] == {"mean": 0.5, "valid": 2}
    md = answer_eval.render_summary(result, name="r", lang="en", model="m")
    recall_row = next(line for line in md.splitlines() if line.startswith("| context_recall"))
    assert recall_row.endswith("| không áp dụng |")


def test_summary_subcommand_makes_no_judge_call(env, monkeypatch):
    run, out_dir, calls, run_cli = env
    out_dir.mkdir()
    rows = [row_of("a", 1, 0.5), row_of("b", 2, 1.0)]
    scored_path(run, out_dir).write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def boom(*a, **k):
        raise AssertionError("không được gọi judge")

    monkeypatch.setattr(answer_eval, "judge_item", boom)
    assert run_cli("summary") == 0
    assert "0.750" in (out_dir / f"{run.stem}.jev-en.md").read_text()


def test_missing_key_stops_before_any_row(env, monkeypatch):
    run, out_dir, calls, run_cli = env
    monkeypatch.setattr(
        answer_eval,
        "get_settings",
        lambda: Settings(_env_file=None, judge_backend="jev", typesafe_api_key=""),
    )
    with pytest.raises(SystemExit):
        run_cli("score")
    assert not scored_path(run, out_dir).exists()


def test_repeats_one_reasks_uncertain_item(env, monkeypatch):
    run, out_dir, calls, run_cli = env

    def fake(item, settings, *, session, lang, repeats):
        calls.append((item.id, repeats))
        return good(uncertain_units=2 if repeats == 1 else 0, faith=0.4 if repeats == 1 else 0.6)

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    run_cli("score")
    assert calls[:2] == [("a", 1), ("a", 3)]
    assert read_scored(scored_path(run, out_dir))["a"]["scores"]["faithfulness"] == 0.6
    calls.clear()
    run_cli("score", "--repeats", "2", "--limit", "1")
    assert calls == []  # đã chấm xong cả hai


def test_compare_uses_paired_intersection(tmp_path, monkeypatch):
    """Backend mặc định là qwen: file đọc và ghi mang hậu tố `.qwen-en`, không đụng file `.jev-en`."""
    monkeypatch.setattr(answer_eval, "get_settings", lambda: Settings(_env_file=None))
    out_dir = tmp_path
    (tmp_path / "ra.qwen-en.jsonl").write_text(
        "\n".join(json.dumps(row_of(str(i), 1, v)) for i, v in {1: 1.0, 2: 0.0, 3: 0.0}.items())
    )
    (tmp_path / "rb.qwen-en.jsonl").write_text(
        "\n".join(json.dumps(row_of(str(i), 1, v)) for i, v in {2: 1.0, 3: 1.0, 4: 1.0}.items())
    )
    assert main(["compare", "--a", "ra.jsonl", "--b", "rb.jsonl", "--out-dir", str(out_dir)]) == 0
    md = (tmp_path / "ra-vs-rb.qwen-en.md").read_text()
    assert "n=2" in md
    report = answer_eval.compare(
        read_scored(tmp_path / "ra.qwen-en.jsonl"), read_scored(tmp_path / "rb.qwen-en.jsonl")
    )
    cell = report["overall"]["faithfulness"]
    assert cell["paired_n"] == 2
    assert cell["a_mean"] == pytest.approx(1 / 3) and cell["b_mean"] == 1.0
    assert cell["paired_a"] == 0.0 and cell["paired_b"] == 1.0


def test_score_ids_filter_keeps_only_listed_items(env, monkeypatch, tmp_path, capsys):
    run, out_dir, calls, run_cli = env

    def fake(item, settings, *, session, lang, repeats):
        calls.append((item.id, repeats))
        return good()

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    sheet = tmp_path / "labels.csv"
    sheet.write_text("id,group\nb,2\nzzz,1\n", encoding="utf-8-sig")
    assert run_cli("score", "--ids", str(sheet)) == 0
    assert [c[0] for c in calls] == ["b"]
    assert "1 id" in capsys.readouterr().out
    assert list(read_scored(scored_path(run, out_dir))) == ["b"]

    calls.clear()
    plain = tmp_path / "ids.txt"
    plain.write_text("a\n\n", encoding="utf-8")
    assert run_cli("score", "--ids", str(plain), "--out-dir", str(tmp_path / "other")) == 0
    assert [c[0] for c in calls] == ["a"]


def test_reask_adds_first_request_tokens(env, monkeypatch):
    run, out_dir, calls, run_cli = env

    def fake(item, settings, *, session, lang, repeats):
        if repeats == 1:
            return JevScores(faithfulness=0.4, repeats=1, uncertain_units=2, input_tokens=100)
        return JevScores(faithfulness=0.6, repeats=3, input_tokens=300)

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    run_cli("score", "--limit", "1")
    row = read_scored(scored_path(run, out_dir))["a"]
    assert row["scores"]["faithfulness"] == 0.6
    assert row["scores"]["input_tokens"] == 400


def test_append_after_unterminated_line_starts_new_line(env, monkeypatch):
    run, out_dir, calls, run_cli = env
    out_dir.mkdir()
    path = scored_path(run, out_dir)
    path.write_text(json.dumps(row_of("a", 1, 0.5)) + '\n{"id": "b", "gro', encoding="utf-8")
    monkeypatch.setattr(answer_eval, "judge_item", lambda item, settings, **k: good())
    run_cli("score")
    lines = path.read_text(encoding="utf-8").split("\n")
    assert lines[1] == '{"id": "b", "gro'
    assert json.loads(lines[2])["id"] == "b"
    assert read_scored(path)["b"]["scores"]["faithfulness"] == 1.0


def test_summary_header_counts_needed_and_scored(env, capsys):
    run, out_dir, calls, run_cli = env
    out_dir.mkdir()
    scored_path(run, out_dir).write_text(
        json.dumps(row_of("a", 1, 0.5) | {"scores": {"repeats": 1, "faithfulness": 0.5}}) + "\n"
    )
    run_cli("summary")
    assert "2 câu cần chấm, 1 đã chấm" in capsys.readouterr().out


def test_unparsed_row_with_metrics_counts_as_valid_but_repeats_zero_does_not():
    ok = row_of("a", 1, 0.5) | {"error": "unparsed: q3"}
    ok["scores"]["repeats"] = 1
    dead = row_of("b", 1, None) | {"error": "HTTP 400"}
    dead["scores"]["repeats"] = 0
    stat = summarise({"a": ok, "b": dead}, [make_item("a"), make_item("b")], [])
    assert stat["overall"]["metrics"]["faithfulness"] == {"mean": 0.5, "valid": 1}
    assert stat["n_scored"] == 1


def _check_env(env, monkeypatch, response):
    run, out_dir, calls, run_cli = env

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, *, json, headers, timeout):
            return response(json)

    monkeypatch.setattr(answer_eval.requests, "Session", Session)
    return run_cli


class Resp:
    def __init__(self, payload, status=200):
        self.status_code, self._p, self.text = status, payload, str(payload)

    def json(self):
        return self._p


def _answers(body, broken=None):
    out = {}
    for qid, q in body["questions"].items():
        if q["type"] == "noul":
            out[qid] = {"noul": 0.9}
        elif q["type"] == "choice":
            probs = {"supported": 0.8, "contradicted": 0.1, "not_addressed": 0.1}
            out[qid] = {"probabilities": probs}
        else:
            out[qid] = {"probabilities": {"0": 0, "1": 0, "2": 0.2, "3": 0.8, "4": 0}}
    if broken is not None:
        for qid, q in body["questions"].items():
            if q["type"] == "choice":
                out[qid] = {"choice": "supported"}  # thiếu probabilities
                broken.append(qid)
                break
    return {"model": "jev-1.14.0", "answers": out}


def test_check_parses_and_prints_metrics_without_writing(env, monkeypatch, capsys):
    run, out_dir, calls, _ = env
    run_cli = _check_env(env, monkeypatch, lambda body: Resp(_answers(body)))
    assert run_cli("check") == 0
    out = capsys.readouterr().out
    assert "Id đọc không được: không" in out and "answer_relevancy" in out
    assert "key" not in out.replace("keys", "")
    assert not out_dir.exists()


def test_check_exits_1_and_names_unparsed_id(env, monkeypatch, capsys):
    run, out_dir, calls, _ = env
    broken: list[str] = []
    run_cli = _check_env(env, monkeypatch, lambda body: Resp(_answers(body, broken)))
    assert run_cli("check") == 1
    out = capsys.readouterr().out
    assert broken and f"Id đọc không được: {broken[0]}" in out
    assert not out_dir.exists()


def test_check_exits_1_on_http_error(env, monkeypatch):
    run_cli = _check_env(env, monkeypatch, lambda body: Resp({"error": "bad"}, 400))
    assert run_cli("check") == 1


def _qwen_reply(body):
    """Phản hồi vLLM giả: true cho mọi Noul, `supported`, mức 3; id lấy từ schema của request."""
    props = body["response_format"]["json_schema"]["schema"]["properties"]
    verdicts = {
        qid: {"boolean": True, "string": "supported", "integer": 3}[p["type"]]
        for qid, p in props.items()
    }
    return Resp(
        {
            "model": "Qwen/Qwen3-32B-AWQ",
            "choices": [{"message": {"content": json.dumps(verdicts)}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 10},
        }
    )


def test_check_qwen_prints_raw_output_and_metrics(env, monkeypatch, capsys):
    run, out_dir, calls, _ = env
    monkeypatch.setattr(answer_eval, "get_settings", lambda: Settings(_env_file=None))
    run_cli = _check_env(env, monkeypatch, _qwen_reply)
    assert run_cli("check") == 0
    out = capsys.readouterr().out
    assert '"relevancy": true' in out and "Id đọc không được: không" in out
    assert not out_dir.exists()


def test_check_qwen_exits_1_on_non_json_output(env, monkeypatch, capsys):
    monkeypatch.setattr(answer_eval, "get_settings", lambda: Settings(_env_file=None))
    bad = {"choices": [{"message": {"content": "xin chào"}, "finish_reason": "stop"}]}
    run_cli = _check_env(env, monkeypatch, lambda body: Resp(bad))
    assert run_cli("check") == 1
    assert "không phải JSON" in capsys.readouterr().out


def test_score_qwen_writes_qwen_file_with_workers(env, monkeypatch):
    run, out_dir, calls, run_cli = env
    monkeypatch.setattr(answer_eval, "get_settings", lambda: Settings(_env_file=None))

    def fake(item, settings, *, session, lang, repeats):
        return good()

    monkeypatch.setattr(answer_eval, "judge_item", fake)
    assert run_cli("score", "--workers", "2") == 0
    rows = (out_dir / f"{run.stem}.qwen-en.jsonl").read_text().splitlines()
    assert [json.loads(r)["id"] for r in rows] == ["a", "b"]
    assert "Qwen3-32B" in (out_dir / f"{run.stem}.qwen-en.md").read_text()
    assert not scored_path(run, out_dir).exists()
