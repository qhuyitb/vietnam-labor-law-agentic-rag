"""Phần thuần của deploy/modal_session.py: tính tiền, ngưỡng dừng, đọc output Modal CLI, hàng đợi
job và chạy tiếp. Không gọi Modal; output mẫu chụp từ modal CLI 1.7.0 ngày 14/12/2026."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from deploy import modal_session as ms

RATES_JSON = json.dumps(
    {
        "cpu_hour_cost": "0.04730",
        "cpu_hour_cost_sandbox": "0.141900",
        "egress_gib_cost": "0.04000",
        "gpu_hour_cost_a10g": "0.99000",
        "gpu_hour_cost_l40s": "1.99000",
        "gpu_hour_cost_h100": "4.29000",
        "mem_gib_hour_cost": "0.00800",
        "volume_storage_gib_month_cost": "0.09000",
    }
)
SUMMARY_JSON = """{
  "metered_cost": "3.21000000",
  "billed_cost": "0E-8",
  "adjustments": {"credits": "-3.21000000"},
  "metered_cost_breakdown": {"volumes": "0E-8"}
}"""
CONTAINERS_JSON = json.dumps(
    [
        {
            "container_id": "ta-01",
            "app_id": "ap-1",
            "app_name": "lawrag-gpu",
            "start_time": "2026-12-14 10:00:00+07:00",
        },
        {
            "container_id": "ta-02",
            "app_id": "ap-1",
            "app_name": "lawrag-gpu",
            "start_time": None,
        },
        {
            "container_id": "ta-03",
            "app_id": "ap-2",
            "app_name": "lawrag-judge",
            "start_time": "2026-12-14 10:01:00+07:00",
        },
    ]
)
APPS_JSON = json.dumps(
    [
        {
            "app_id": "ap-1",
            "description": "lawrag-gpu",
            "state": "deployed",
            "tasks": "2",
            "created_at": "2026-12-14 09:00:00+07:00",
            "stopped_at": None,
        },
        {
            "app_id": "ap-0",
            "description": "lawrag-gpu",
            "state": "stopped",
            "tasks": "0",
            "created_at": "2026-12-13 09:00:00+07:00",
            "stopped_at": "2026-12-13 11:00:00+07:00",
        },
        {
            "app_id": "ap-2",
            "description": "lawrag-judge",
            "state": "stopped",
            "tasks": "0",
            "created_at": "2026-12-14 08:00:00+07:00",
            "stopped_at": "2026-12-14 08:30:00+07:00",
        },
    ]
)


def test_rates_and_hourly_cost_match_docs() -> None:
    rates = ms.parse_rates(RATES_JSON)
    # Khớp số trong docs/huong-dan-chay.md 3.7.2 và 3.7.4: ~1,37 và ~2,44 USD/giờ
    assert ms.hourly_cost(ms.APPS["lawrag-gpu"], rates) == pytest.approx(1.3712)
    assert ms.hourly_cost(ms.APPS["lawrag-judge"], rates) == pytest.approx(2.4352)
    assert ms.parse_rates(json.dumps({k: str(v) for k, v in ms.FALLBACK_RATES.items()})) == (
        ms.FALLBACK_RATES
    )


def test_rates_missing_key_raises() -> None:
    with pytest.raises(KeyError):
        ms.parse_rates(json.dumps({"cpu_hour_cost": "0.05"}))


def test_parse_billing_and_containers_and_apps() -> None:
    assert ms.parse_billing_summary(SUMMARY_JSON) == pytest.approx(3.21)
    assert ms.parse_billing_summary('{"metered_cost": "0E-8"}') == 0.0
    assert ms.parse_containers(CONTAINERS_JSON) == {"lawrag-gpu": 2, "lawrag-judge": 1}
    assert ms.parse_containers("[]") == {}
    apps = ms.parse_apps(APPS_JSON)
    assert not ms.app_stopped(apps, "lawrag-gpu")  # một dòng còn deployed
    assert ms.app_stopped(apps, "lawrag-judge")
    assert ms.app_stopped(apps, "chua-tung-deploy")
    stopping = ms.parse_apps(
        json.dumps([{"description": "lawrag-gpu", "state": "stopping...", "tasks": "1"}])
    )
    assert not ms.app_stopped(stopping, "lawrag-gpu")  # còn task thì chưa coi là dừng


def test_parse_exports_expands_key_from_env() -> None:
    output = """LLM sẵn sàng, LLM_API_KEY trong shell khớp secret

LLM:      https://ws--lawrag-llm.modal.run/v1
Reranker: https://ws--lawrag-rerank.modal.run/<LLM_API_KEY>
Trong shell đã export LLM_API_KEY (giá trị của secret), đặt thêm:
  export LLM_BASE_URL=https://ws--lawrag-llm.modal.run/v1 LLM_MODEL=Qwen/Qwen3-14B-AWQ LLM_PROVIDER_KIND=vllm
  export RERANKER_BACKEND=vllm RERANKER_URL="https://ws--lawrag-rerank.modal.run/$LLM_API_KEY"
rồi make llm-check && make rerank-check trước khi đo; xong buổi: make modal-down
"""
    env = ms.parse_exports(output, {"LLM_API_KEY": "k" * 32})
    assert env == {
        "LLM_BASE_URL": "https://ws--lawrag-llm.modal.run/v1",
        "LLM_MODEL": "Qwen/Qwen3-14B-AWQ",
        "LLM_PROVIDER_KIND": "vllm",
        "RERANKER_BACKEND": "vllm",
        "RERANKER_URL": "https://ws--lawrag-rerank.modal.run/" + "k" * 32,
    }
    judge = ms.parse_exports(
        "  export JUDGE_BACKEND=qwen JUDGE_BASE_URL=https://ws--lawrag-judge.modal.run/v1 "
        'JUDGE_MODEL=Qwen/Qwen3-32B-AWQ JUDGE_API_KEY="${LLM_API_KEY}"',
        {"LLM_API_KEY": "abc"},
    )
    assert judge["JUDGE_API_KEY"] == "abc"


def test_tracker_accrues_by_max_count_over_interval() -> None:
    hourly = {"lawrag-gpu": 3600.0, "lawrag-judge": 7200.0}  # 1 và 2 USD/giây cho dễ tính
    t = ms.SpendTracker(baseline=5.0, hourly=hourly, started_at=100.0)
    t.observe(110.0, {"lawrag-gpu": 2})  # 10 s × max(0, 2) × 1
    assert t.accrued == pytest.approx(20.0)
    t.observe(115.0, {})  # container vừa tắt: vẫn tính 2 cho cả khoảng 5 s
    assert t.accrued == pytest.approx(30.0)
    t.observe(120.0, {"other-app": 1})  # app lạ tính theo giá đắt nhất
    assert t.accrued == pytest.approx(40.0)
    assert t.estimate() == pytest.approx(45.0)


def test_tracker_uses_max_of_billing_and_accrual() -> None:
    t = ms.SpendTracker(baseline=10.0, hourly={"lawrag-gpu": 3600.0}, started_at=0.0)
    t.observe(2.0, {"lawrag-gpu": 1})
    assert t.estimate() == pytest.approx(12.0)
    t.billing(11.0)  # billing còn trễ: giữ số ước lượng lớn hơn
    assert t.estimate() == pytest.approx(12.0)
    t.billing(20.0)  # billing đã vượt ước lượng
    assert t.estimate() == pytest.approx(20.0)
    t.billing(15.0)  # không bao giờ đi lùi
    assert t.estimate() == pytest.approx(20.0)


def test_worst_counts_and_cap_decision() -> None:
    assert ms.worst_counts(["lawrag-gpu", "x"]) == {"lawrag-gpu": 4}
    assert ms.worst_counts(["lawrag-judge"]) == {"lawrag-judge": 1}
    assert not ms.over_budget(28.99, 29.0)
    assert ms.over_budget(29.0, 29.0)
    # 4 card A10 (~5,48 USD/giờ) từ 20 USD: chạm 29 USD sau khoảng 1 giờ 38 phút
    rates = ms.FALLBACK_RATES
    t = ms.SpendTracker(
        baseline=20.0,
        hourly={"lawrag-gpu": ms.hourly_cost(ms.APPS["lawrag-gpu"], rates)},
        started_at=0.0,
    )
    t.observe(97 * 60, {"lawrag-gpu": 4})
    assert not ms.over_budget(t.estimate(), 29.0)
    t.observe(100 * 60, {"lawrag-gpu": 4})
    assert ms.over_budget(t.estimate(), 29.0)


class FakeHandle:
    def __init__(self, code: int, polls: int, log: list[str], name: str):
        self.code, self.left, self.log, self.name = code, polls, log, name
        self.killed = False

    def poll(self) -> int | None:
        if self.left > 0:
            self.left -= 1
            return None
        return self.code

    def kill(self) -> None:
        self.killed = True
        self.log.append(f"kill {self.name}")


def _jobs(*ids: str) -> list[ms.Job]:
    return [ms.Job(i, f"echo {i}") for i in ids]


def test_queue_keeps_slots_full_and_retries_once() -> None:
    events: list[str] = []
    live: list[FakeHandle] = []
    plan = {
        ("a", 1): (0, 3),
        ("b", 1): (1, 0),
        ("b", 2): (0, 0),
        ("c", 1): (2, 1),
        ("c", 2): (2, 0),
        ("d", 1): (0, 0),
    }

    def launch(job: ms.Job, attempt: int) -> FakeHandle:
        code, polls = plan[(job.id, attempt)]
        h = FakeHandle(code, polls, events, job.id)
        live.append(h)
        events.append(f"start {job.id}#{attempt}")
        return h

    state: dict[str, dict] = {}
    results = ms.run_queue(
        "measure",
        _jobs("a", "b", "c", "d"),
        2,
        launch,
        lambda: None,
        record=state.__setitem__,
        sleep=lambda _s: None,
        log=lambda _m: None,
    )
    assert results == {"a": 0, "b": 0, "c": 2, "d": 0}
    # hai lượt đầu bật cùng lúc; b lỗi xong thì c vào ngay, lượt lại của b xếp cuối hàng
    assert events[:3] == ["start a#1", "start b#1", "start c#1"]
    assert events.index("start d#1") < events.index("start b#2")
    assert state["measure/b"]["status"] == "ok" and state["measure/b"]["attempts"] == 2
    assert state["measure/c"] == {
        "status": "failed",
        "exit": 2,
        "attempts": 2,
        "digest": ms.Job("c", "echo c").digest,
    }


def test_queue_budget_stop_kills_running_jobs() -> None:
    events: list[str] = []
    ticks = {"n": 0}

    def tick() -> None:
        ticks["n"] += 1
        if ticks["n"] == 3:
            raise ms.BudgetExceededError("hết tiền")

    started: list[str] = []

    def launch(job: ms.Job, _attempt: int) -> FakeHandle:
        started.append(job.id)
        return FakeHandle(0, 100, events, job.id)

    with pytest.raises(ms.BudgetExceededError):
        ms.run_queue(
            "measure",
            _jobs("a", "b", "c"),
            2,
            launch,
            tick,
            record=lambda *_: None,
            sleep=lambda _s: None,
            log=lambda _m: None,
        )
    assert started == ["a", "b"]  # c không bao giờ được mở
    assert sorted(events) == ["kill a", "kill b"]


def test_pending_jobs_resume_skips_done_with_same_command() -> None:
    a, b, c = _jobs("a", "b", "c")
    state = {
        "measure/a": {"status": "ok", "digest": a.digest},
        "measure/b": {"status": "failed", "digest": b.digest},
        "measure/c": {"status": "ok", "digest": "lenh-cu"},
        "judge/a": {"status": "ok", "digest": a.digest},
    }
    assert [j.id for j in ms.pending_jobs("measure", [a, b, c], state)] == ["b", "c"]
    assert [j.id for j in ms.pending_jobs("judge", [a, b], state)] == ["b"]


def test_shipped_job_file_matches_runbook() -> None:
    phases = ms.load_phases(Path("deploy/session_jobs.toml"))
    assert [(p.name, p.app) for p in phases] == [
        ("measure", "lawrag-gpu"),
        ("judge", "lawrag-judge"),
    ]
    measure, judge = phases
    # mục 3.7.3: 16 lượt + HITL; judge chấm đúng từng file mà phase đo ghi ra
    assert len(measure.jobs) == 17
    # 8 lượt × --workers 4 = 32 request = 4 card × 8 request mỗi card (target_inputs)
    assert measure.concurrency * 4 == ms.APPS["lawrag-gpu"].max_containers * 8
    outs = {j.cmd.split("--out ")[1].split('"')[0] for j in measure.jobs}
    scored = {j.cmd.split("--file ")[1].split(" ")[0] for j in judge.jobs}
    assert outs == scored and len(outs) == 17
    assert measure.preflight == ["make llm-check", "make rerank-check"]


def test_load_phases_rejects_unknown_app_and_duplicate_ids(tmp_path: Path) -> None:
    bad = tmp_path / "jobs.toml"
    bad.write_text('[[phase]]\nname="x"\napp="khac"\nup="u"\ndown="d"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="app lạ"):
        ms.load_phases(bad)
    bad.write_text(
        '[[phase]]\nname="x"\napp="lawrag-gpu"\nup="u"\ndown="d"\n'
        '[[phase.jobs]]\nid="a"\ncmd="1"\n[[phase.jobs]]\nid="a"\ncmd="2"\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="trùng id"):
        ms.load_phases(bad)


def test_dry_run_prints_plan_without_modal(capsys: pytest.CaptureFixture[str], tmp_path) -> None:
    code = ms.main(["--dry-run", "--phase", "judge", "--state", str(tmp_path / "s.json")])
    assert code == ms.EXIT_OK
    out = capsys.readouterr().out
    assert "[judge] app lawrag-judge, song song 2, còn 17/17 job" in out


FAKE_MODAL = """#!/usr/bin/env bash
# modal giả: ghi lại lệnh, trả JSON mẫu
echo "$@" >> "$FAKE_LOG"
case "$1 $2" in
  "billing rates") echo '%s' ;;
  "billing summary") echo "{\\"metered_cost\\": \\"$FAKE_SPENT\\"}" ;;
  "container list") echo '[]' ;;
  "app list") echo '[{"description": "lawrag-gpu", "state": "stopped", "tasks": "0"}]' ;;
  "app stop") ;;
esac
"""


def _fake_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, spent: str) -> Path:
    fake = tmp_path / "modal"
    fake.write_text(FAKE_MODAL % RATES_JSON, encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setattr(ms, "MODAL", str(fake))
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "calls.log"))
    monkeypatch.setenv("FAKE_SPENT", spent)
    monkeypatch.setenv("LLM_API_KEY", "k" * 32)
    jobs = tmp_path / "jobs.toml"
    jobs.write_text(
        f"""[[phase]]
name = "measure"
app = "lawrag-gpu"
up = "echo '  export LLM_BASE_URL=http://u/v1 RERANKER_URL=\\"http://r/$LLM_API_KEY\\"'"
down = "{fake} app stop lawrag-gpu -y"
concurrency = 2
preflight = ["test \\"$RERANKER_URL\\" = http://r/$LLM_API_KEY"]
[[phase.jobs]]
id = "ok"
cmd = "echo $LLM_BASE_URL > {tmp_path}/out.txt"
[[phase.jobs]]
id = "bad"
cmd = "exit 3"
""",
        encoding="utf-8",
    )
    return jobs


def _run(tmp_path: Path, jobs: Path) -> int:
    return ms.main(
        [
            "--jobs", str(jobs),
            "--state", str(tmp_path / "state.json"),
            "--log-dir", str(tmp_path / "logs"),
            "--poll-seconds", "0",
        ]
    )  # fmt: skip


def test_session_end_to_end_with_fake_modal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = _fake_session(tmp_path, monkeypatch, "1.00")
    assert _run(tmp_path, jobs) == ms.EXIT_JOBS_FAILED  # job "bad" lỗi cả hai lượt
    assert (tmp_path / "out.txt").read_text().strip() == "http://u/v1"  # env từ dòng export
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["measure/ok"]["status"] == "ok"
    assert state["measure/bad"] == {**state["measure/bad"], "status": "failed", "attempts": 2}
    calls = (tmp_path / "calls.log").read_text()
    assert "app stop lawrag-gpu -y" in calls and "app list --json" in calls
    # chạy lại: job ok bỏ qua, chỉ job lỗi chạy lại
    (tmp_path / "out.txt").unlink()
    assert _run(tmp_path, jobs) == ms.EXIT_JOBS_FAILED
    assert not (tmp_path / "out.txt").exists()


def test_session_refuses_to_start_over_budget_and_stops_apps(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs = _fake_session(tmp_path, monkeypatch, "29.50")
    assert _run(tmp_path, jobs) == ms.EXIT_BUDGET
    assert not (tmp_path / "out.txt").exists()
    calls = (tmp_path / "calls.log").read_text()
    # chạm ngưỡng thì dừng cả hai app của dự án, dù chưa bật app nào
    assert "app stop lawrag-gpu -y" in calls and "app stop lawrag-judge -y" in calls


def test_child_env_drops_outer_make_variables():
    # Chạy qua `make modal-session ARGS=...` thì make con trong job không được nhận ARGS đó
    env = ms.child_env({"ARGS": "--phase measure", "MAKEFLAGS": "w -- ARGS=x", "PATH": "/bin"})
    assert env == {"PATH": "/bin"}
