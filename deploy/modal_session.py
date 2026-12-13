"""Chạy một buổi GPU trên Modal: hàng đợi lượt đo, chặn chi phí theo credit, tự dừng app khi xong.

    python deploy/modal_session.py --jobs deploy/session_jobs.toml            # mọi phase theo thứ tự
    python deploy/modal_session.py --jobs deploy/session_jobs.toml --phase judge
    python deploy/modal_session.py --jobs deploy/session_jobs.toml --dry-run  # chỉ in kế hoạch

Ba việc:

1. **Hàng đợi.** File TOML chia phase (`measure` dùng app `lawrag-gpu`, `judge` dùng `lawrag-judge`).
   Mỗi phase: chạy lệnh `up` (deploy, đánh thức container), lấy các dòng `export ...` mà lệnh đó in ra
   làm env cho job, chạy `preflight` tuần tự (phải pass), rồi chạy job song song tối đa `concurrency`
   lượt; lượt nào xong thì lượt kế tiếp vào ngay để card không rảnh. Mỗi job một file log, mã thoát
   ghi vào file trạng thái; chạy lại thì bỏ qua job đã xong (cùng lệnh), job lỗi được chạy lại một lần.
   Xong phase thì chạy lệnh `down` và kiểm `modal app list` rằng app đã dừng, rồi mới sang phase sau:
   hai app không bao giờ cùng sống.
2. **Chặn chi phí.** Ước lượng tiền đã dùng trong tháng theo thời gian thực:
   `modal billing summary` (metered_cost, trước khi trừ credit) lúc bắt đầu, cộng tiền tích lũy tính
   mỗi ~60 giây từ số container đang chạy của từng app (`modal container list --json`) nhân đơn giá
   theo giây (GPU + CPU + RAM của app, lấy từ `modal billing rates --json`). Billing summary gom theo
   giờ nên trễ; cứ ~10 phút đọc lại và lấy số lớn hơn của hai cách. Không đọc được số container thì
   tính như app đang chạy đủ `max_containers`. Chạm ngưỡng dừng (mặc định 29 USD trên credit 30 USD):
   không mở job mới, giết job đang chạy, `modal app stop` cả hai app, thoát mã 3.
3. **Dọn dẹp.** Hết hàng đợi, Ctrl+C, SIGTERM/SIGHUP hay lỗi bất kỳ đều đi qua `finally`: giết job,
   chạy `down` của app đã bật, kiểm lại bằng `modal app list`. Chỉ `kill -9` tiến trình này là không
   dọn được; khi đó app vẫn tự tắt container sau `scaledown_window` không có request.

Ngưỡng cứng thật sự là spend limit của workspace trên trang Usage & Billing của Modal; script này là
lớp chặn thứ hai, ước lượng nên có thể lệch vài phần trăm so với hóa đơn.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

MODAL = os.environ.get("MODAL", "modal")
# Biến make truyền xuống tiến trình con khi runner chạy qua `make modal-session ARGS=...`: giữ lại
# thì `make llm-check` trong job nhận luôn ARGS của runner (ví dụ `--phase measure`) và lỗi
MAKE_VARS = ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES", "ARGS")


def child_env(environ: Mapping[str, str]) -> dict[str, str]:
    """Env cho lệnh up/preflight/job: env hiện tại bỏ các biến của make bên ngoài."""
    return {k: v for k, v in environ.items() if k not in MAKE_VARS}


# Đơn giá dự phòng khi `modal billing rates --json` lỗi (modal.com/pricing và `modal billing rates`
# xem ngày 14/12/2026), USD/giờ.
FALLBACK_RATES = {
    "gpu_hour_cost_a10g": 0.99,
    "gpu_hour_cost_l40s": 1.99,
    "cpu_hour_cost": 0.0473,
    "mem_gib_hour_cost": 0.008,
}


@dataclass(frozen=True)
class AppSpec:
    """Tài nguyên một container của app, chép từ `deploy/modal_gpu.py` và `deploy/modal_judge.py`
    (không import được hai file đó vì chúng cần gói `modal`). Đổi ở đó thì đổi ở đây."""

    gpu_rate_key: str
    cpu: float
    memory_gib: float
    max_containers: int


APPS: dict[str, AppSpec] = {
    "lawrag-gpu": AppSpec("gpu_hour_cost_a10g", cpu=4.0, memory_gib=24.0, max_containers=4),
    "lawrag-judge": AppSpec("gpu_hour_cost_l40s", cpu=4.0, memory_gib=32.0, max_containers=1),
}

EXIT_OK, EXIT_JOBS_FAILED, EXIT_CONFIG, EXIT_BUDGET, EXIT_TEARDOWN, EXIT_INTERRUPTED = (
    0,
    1,
    2,
    3,
    4,
    130,
)


class BudgetExceededError(RuntimeError):
    """Ước lượng chi phí chạm ngưỡng dừng."""


class Interrupted(KeyboardInterrupt):
    """SIGTERM/SIGHUP, xử lý như Ctrl+C."""


# ---------------------------------------------------------------- phần thuần: chi phí


def parse_rates(text: str) -> dict[str, float]:
    """Đọc JSON của `modal billing rates --json`, giữ các khóa cần cho `APPS` (USD/giờ)."""
    data = json.loads(text)
    rates = {key: float(data[key]) for key in FALLBACK_RATES}
    if any(value <= 0 for value in rates.values()):
        raise ValueError(f"đơn giá không hợp lệ: {rates}")
    return rates


def hourly_cost(spec: AppSpec, rates: Mapping[str, float]) -> float:
    """USD/giờ của một container: GPU + số nhân xin × giá CPU + GiB RAM xin × giá RAM."""
    return (
        rates[spec.gpu_rate_key]
        + spec.cpu * rates["cpu_hour_cost"]
        + spec.memory_gib * rates["mem_gib_hour_cost"]
    )


def parse_billing_summary(text: str) -> float:
    """`metered_cost` của `modal billing summary --json`: tiền dùng trong kỳ, trước khi trừ credit."""
    return float(json.loads(text)["metered_cost"])


def parse_containers(text: str) -> dict[str, int]:
    """Đếm container đang chạy theo tên app từ `modal container list --json`
    (mỗi phần tử có `container_id`, `app_id`, `app_name`, `start_time`)."""
    counts: dict[str, int] = {}
    for row in json.loads(text):
        name = row.get("app_name") or row.get("app_id") or "?"
        counts[name] = counts.get(name, 0) + 1
    return counts


def parse_apps(text: str) -> dict[str, list[tuple[str, int]]]:
    """`modal app list --json` -> tên app -> danh sách (state, số task). Một tên có thể có nhiều dòng
    (các lần deploy cũ đã dừng)."""
    apps: dict[str, list[tuple[str, int]]] = {}
    for row in json.loads(text):
        tasks = int(row.get("tasks") or 0)
        apps.setdefault(row.get("description", ""), []).append((row.get("state", ""), tasks))
    return apps


def app_stopped(apps: Mapping[str, list[tuple[str, int]]], name: str) -> bool:
    """App coi là đã dừng khi mọi dòng cùng tên ở trạng thái stopped/stopping và không còn task."""
    return all(state.startswith("stop") and tasks == 0 for state, tasks in apps.get(name, []))


def parse_exports(output: str, environ: Mapping[str, str]) -> dict[str, str]:
    """Lấy biến từ các dòng `export A=B C="..$LLM_API_KEY.."` mà `make modal-up` / `judge-up` in ra.
    `$VAR` và `${VAR}` thay bằng giá trị trong `environ` (khóa không bao giờ in ra log)."""
    env: dict[str, str] = {}

    def expand(value: str) -> str:
        return re.sub(
            r"\$\{(\w+)\}|\$(\w+)", lambda m: environ.get(m.group(1) or m.group(2), ""), value
        )

    for line in output.splitlines():
        line = line.strip()
        if not line.startswith("export "):
            continue
        for token in shlex.split(line[len("export ") :]):
            if "=" in token:
                key, value = token.split("=", 1)
                env[key] = expand(value)
    return env


@dataclass
class SpendTracker:
    """Ước lượng tiền đã dùng trong tháng.

    `accrued` cộng dồn từng khoảng giữa hai lần đếm container: mỗi app tính
    max(số container lần trước, lần này) × đơn giá × thời gian, để container bật giữa hai lần đếm vẫn
    bị tính cả khoảng. Lần đếm lỗi thì dùng `worst` (app đang bật coi như chạy đủ `max_containers`).
    """

    baseline: float
    hourly: Mapping[str, float]
    started_at: float
    accrued: float = 0.0
    billed: float = 0.0
    last_t: float = field(default=0.0)
    last_counts: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.last_t = self.started_at
        self.billed = self.baseline

    def rate_of(self, app: str) -> float:
        # Container của app lạ trong workspace: tính theo đơn giá đắt nhất đã biết cho chắc
        return self.hourly.get(app, max(self.hourly.values()))

    def observe(self, t: float, counts: Mapping[str, int]) -> None:
        dt = max(0.0, t - self.last_t)
        for app in set(counts) | set(self.last_counts):
            n = max(counts.get(app, 0), self.last_counts.get(app, 0))
            self.accrued += n * self.rate_of(app) / 3600.0 * dt
        self.last_t = t
        self.last_counts = dict(counts)

    def billing(self, value: float) -> None:
        self.billed = max(self.billed, value)

    def estimate(self) -> float:
        return max(self.baseline + self.accrued, self.billed)


def worst_counts(active_apps: Iterable[str]) -> dict[str, int]:
    return {app: APPS[app].max_containers for app in active_apps if app in APPS}


def over_budget(estimate: float, stop_at: float) -> bool:
    return estimate >= stop_at


# ---------------------------------------------------------------- phần thuần: job và trạng thái


@dataclass(frozen=True)
class Job:
    id: str
    cmd: str

    @property
    def digest(self) -> str:
        return hashlib.sha256(self.cmd.encode()).hexdigest()[:12]


@dataclass
class Phase:
    name: str
    app: str
    up: str
    down: str
    concurrency: int
    env: dict[str, str]
    preflight: list[str]
    jobs: list[Job]


def load_phases(path: Path) -> list[Phase]:
    """Đọc file TOML: mỗi `[[phase]]` có name, app, up, down, concurrency, env, preflight, jobs."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    phases = []
    for raw in data.get("phase", []):
        if raw["app"] not in APPS:
            raise ValueError(f"phase {raw['name']}: app lạ {raw['app']!r}, biết {sorted(APPS)}")
        jobs = [Job(j["id"], j["cmd"]) for j in raw.get("jobs", [])]
        ids = [j.id for j in jobs]
        if len(ids) != len(set(ids)):
            raise ValueError(f"phase {raw['name']}: trùng id job")
        phases.append(
            Phase(
                name=raw["name"],
                app=raw["app"],
                up=raw["up"],
                down=raw["down"],
                concurrency=int(raw.get("concurrency", 4)),
                env={k: str(v) for k, v in raw.get("env", {}).items()},
                preflight=list(raw.get("preflight", [])),
                jobs=jobs,
            )
        )
    names = [p.name for p in phases]
    if len(names) != len(set(names)):
        raise ValueError("trùng tên phase")
    return phases


def state_key(phase: str, job: Job) -> str:
    return f"{phase}/{job.id}"


def pending_jobs(phase: str, jobs: list[Job], state: Mapping[str, Any]) -> list[Job]:
    """Job chưa xong: bỏ qua job đã thoát 0 với đúng lệnh này (đổi lệnh thì chạy lại)."""
    out = []
    for job in jobs:
        rec = state.get(state_key(phase, job))
        if rec and rec.get("status") == "ok" and rec.get("digest") == job.digest:
            continue
        out.append(job)
    return out


class Handle(Protocol):
    def poll(self) -> int | None: ...

    def kill(self) -> None: ...


def run_queue(
    phase: str,
    jobs: list[Job],
    concurrency: int,
    launch: Callable[[Job, int], Handle],
    tick: Callable[[], None],
    record: Callable[[str, dict[str, Any]], None],
    sleep: Callable[[float], None] = time.sleep,
    max_attempts: int = 2,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Chạy job song song tối đa `concurrency`, lượt nào xong thì đưa lượt kế vào ngay.

    Job thoát khác 0 được xếp lại cuối hàng một lần (tổng `max_attempts` lượt). `tick` gọi mỗi vòng
    để kiểm chi phí; nó ném `BudgetExceededError` (hoặc người dùng Ctrl+C) thì mọi job đang chạy bị giết
    trước khi ngoại lệ đi tiếp. Trả về mã thoát cuối của từng job.
    """
    queue: list[tuple[Job, int]] = [(job, 1) for job in jobs]
    running: list[tuple[Job, int, Handle]] = []
    results: dict[str, int] = {}
    try:
        while queue or running:
            tick()
            while queue and len(running) < concurrency:
                job, attempt = queue.pop(0)
                log(f"[{phase}] bắt đầu {job.id} (lượt {attempt})")
                running.append((job, attempt, launch(job, attempt)))
            still = []
            for job, attempt, handle in running:
                code = handle.poll()
                if code is None:
                    still.append((job, attempt, handle))
                    continue
                status = "ok" if code == 0 else "failed"
                record(
                    state_key(phase, job),
                    {"status": status, "exit": code, "attempts": attempt, "digest": job.digest},
                )
                log(f"[{phase}] xong {job.id}: mã {code}")
                if code != 0 and attempt < max_attempts:
                    queue.append((job, attempt + 1))
                else:
                    results[job.id] = code
            running = still
            if queue or running:
                sleep(1.0)
    finally:
        for job, _, handle in running:
            log(f"[{phase}] giết {job.id}")
            handle.kill()
    return results


# ---------------------------------------------------------------- phần chạm hệ thống


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Logger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = path.open("a", encoding="utf-8")

    def __call__(self, msg: str) -> None:
        line = f"{_now()} {msg}"
        print(line, flush=True)
        self.stream.write(line + "\n")
        self.stream.flush()


class ProcHandle:
    """Một job chạy bằng bash trong session riêng, để giết được cả cây tiến trình (make -> python)."""

    def __init__(self, cmd: str, env: Mapping[str, str], log_path: Path):
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self.out = log_path.open("a", encoding="utf-8")
        self.out.write(f"\n===== {_now()} $ {cmd}\n")
        self.out.flush()
        self.proc = subprocess.Popen(
            ["bash", "-c", cmd],
            env=dict(env),
            stdout=self.out,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    def poll(self) -> int | None:
        code = self.proc.poll()
        if code is not None:
            self.out.close()
        return code

    def kill(self) -> None:
        if self.proc.poll() is not None:
            return
        for sig, wait in ((signal.SIGTERM, 15), (signal.SIGKILL, 5)):
            try:
                os.killpg(self.proc.pid, sig)
            except ProcessLookupError:
                return
            try:
                self.proc.wait(timeout=wait)
                return
            except subprocess.TimeoutExpired:
                continue


def modal_json(*args: str, timeout: float = 60) -> str:
    result = subprocess.run(
        [MODAL, *args, "--json"], capture_output=True, text=True, timeout=timeout, check=True
    )
    return result.stdout


class Guard:
    """Gọi Modal theo chu kỳ để cập nhật `SpendTracker`; ném `BudgetExceededError` khi chạm ngưỡng."""

    def __init__(
        self, tracker: SpendTracker, stop_at: float, cap: float, log: Callable[[str], None], args
    ):
        self.tracker = tracker
        self.stop_at = stop_at
        self.cap = cap
        self.log = log
        self.poll_s = args.poll_seconds
        self.billing_s = args.billing_seconds
        self.report_s = args.report_seconds
        self.active: set[str] = set()
        t = time.monotonic()
        self.next_poll = t
        self.next_billing = t + self.billing_s
        self.next_report = t

    def tick(self) -> None:
        t = time.monotonic()
        if t >= self.next_poll:
            self.next_poll = t + self.poll_s
            try:
                counts = parse_containers(modal_json("container", "list"))
            except (subprocess.SubprocessError, ValueError, OSError) as exc:
                counts = worst_counts(self.active)
                self.log(f"[chi phí] không đếm được container ({exc!r}), tính như {counts}")
            self.tracker.observe(t, counts)
        if t >= self.next_billing:
            self.next_billing = t + self.billing_s
            try:
                self.tracker.billing(parse_billing_summary(modal_json("billing", "summary")))
            except (subprocess.SubprocessError, ValueError, KeyError, OSError) as exc:
                self.log(f"[chi phí] không đọc được billing summary: {exc!r}")
        estimate = self.tracker.estimate()
        if t >= self.next_report:
            self.next_report = t + self.report_s
            self.log(
                f"[chi phí] ước lượng {estimate:.2f} USD (đầu buổi {self.tracker.baseline:.2f}, "
                f"buổi này +{self.tracker.accrued:.2f}, billing {self.tracker.billed:.2f}); "
                f"ngưỡng dừng {self.stop_at:.2f} / credit {self.cap:.2f}; "
                f"container {self.tracker.last_counts}"
            )
        if over_budget(estimate, self.stop_at):
            raise BudgetExceededError(
                f"ước lượng {estimate:.2f} USD chạm ngưỡng dừng {self.stop_at:.2f} USD"
            )


class Session:
    def __init__(self, args, phases: list[Phase], log: Callable[[str], None]):
        self.args = args
        self.phases = phases
        self.log = log
        self.state_path: Path = args.state
        self.state: dict[str, Any] = (
            json.loads(self.state_path.read_text(encoding="utf-8"))
            if self.state_path.is_file()
            else {}
        )
        self.started: dict[str, str] = {}  # app -> lệnh down
        self.guard: Guard | None = None

    def record(self, key: str, rec: dict[str, Any]) -> None:
        self.state[key] = {**rec, "at": _now()}
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)

    def wait(self, handle: ProcHandle) -> int:
        """Chờ một lệnh tuần tự (up, preflight) mà vẫn kiểm chi phí mỗi giây."""
        try:
            while (code := handle.poll()) is None:
                assert self.guard is not None
                self.guard.tick()
                time.sleep(1.0)
            return code
        finally:
            handle.kill()

    def run_phase(self, phase: Phase) -> dict[str, int]:
        jobs = pending_jobs(phase.name, phase.jobs, self.state)
        if not jobs:
            self.log(f"[{phase.name}] mọi job đã xong, bỏ qua phase")
            return {}
        for other in list(self.started):
            if other != phase.app:
                self.stop_app(other)
        logs = self.args.log_dir / phase.name
        self.log(f"[{phase.name}] bật app {phase.app}: {phase.up}")
        self.started[phase.app] = phase.down
        assert self.guard is not None
        self.guard.active = set(self.started)
        up_log = logs / "_up.log"
        base = child_env(os.environ)
        code = self.wait(ProcHandle(phase.up, base, up_log))
        if code != 0:
            raise RuntimeError(f"[{phase.name}] lệnh up thoát {code}, xem {up_log}")
        env = {**base, **phase.env}
        exports = parse_exports(up_log.read_text(encoding="utf-8"), env)
        env.update(exports)
        self.log(f"[{phase.name}] env từ up: {sorted(exports)}")
        for i, cmd in enumerate(phase.preflight):
            path = logs / f"_preflight{i}.log"
            self.log(f"[{phase.name}] preflight: {cmd}")
            if (code := self.wait(ProcHandle(cmd, env, path))) != 0:
                raise RuntimeError(f"[{phase.name}] preflight thoát {code}, xem {path}")
        results = run_queue(
            phase.name,
            jobs,
            phase.concurrency,
            launch=lambda job, _attempt: ProcHandle(job.cmd, env, logs / f"{job.id}.log"),
            tick=self.guard.tick,
            record=self.record,
            log=self.log,
        )
        self.stop_app(phase.app)
        return results

    def stop_app(self, app: str) -> None:
        down = self.started.get(app, f"{MODAL} app stop {app} -y")
        self.log(f"dừng {app}: {down}")
        subprocess.run(["bash", "-c", down], timeout=300, check=False)
        if self.verify_stopped([app]):
            self.started.pop(app, None)
            if self.guard is not None:
                self.guard.active.discard(app)

    def verify_stopped(self, names: list[str], tries: int = 6) -> bool:
        for _ in range(tries):
            try:
                apps = parse_apps(modal_json("app", "list"))
                if all(app_stopped(apps, n) for n in names):
                    self.log(f"đã kiểm bằng modal app list: {names} đã dừng")
                    return True
            except (subprocess.SubprocessError, ValueError, OSError) as exc:
                self.log(f"không đọc được modal app list: {exc!r}")
            time.sleep(10)
        self.log(f"CẢNH BÁO: chưa thấy {names} dừng; chạy tay: {MODAL} app stop <tên> -y")
        return False

    def teardown(self, every_app: bool) -> bool:
        """Dừng app đã bật (hoặc mọi app của dự án khi chạm ngưỡng). Trả về True nếu kiểm thấy đã dừng."""
        targets = sorted(set(APPS) if every_app else set(self.started))
        for app in targets:
            if app not in self.started:
                self.started[app] = f"{MODAL} app stop {app} -y"
            self.stop_app(app)
        return not self.started


def _start_tracker(args, log: Logger) -> SpendTracker:
    try:
        rates = parse_rates(modal_json("billing", "rates"))
        log(f"đơn giá từ modal billing rates: {rates}")
    except (subprocess.SubprocessError, ValueError, KeyError, OSError) as exc:
        rates = dict(FALLBACK_RATES)
        log(f"không đọc được modal billing rates ({exc!r}), dùng đơn giá 14/12/2026: {rates}")
    hourly = {app: hourly_cost(spec, rates) for app, spec in APPS.items()}
    log("USD/giờ mỗi container: " + ", ".join(f"{a} {v:.3f}" for a, v in hourly.items()))
    baseline = parse_billing_summary(modal_json("billing", "summary"))
    log(f"đã dùng trong tháng (billing summary, trước credit): {baseline:.2f} USD")
    return SpendTracker(baseline=baseline, hourly=hourly, started_at=time.monotonic())


def _raise_interrupt(signum: int, _frame: Any) -> None:
    raise Interrupted(f"nhận tín hiệu {signal.Signals(signum).name}")


def _ignore_during_teardown(signum: int, _frame: Any) -> None:
    print(f"đang dừng app, bỏ qua {signal.Signals(signum).name}; chờ dọn xong", flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--jobs", type=Path, default=Path("deploy/session_jobs.toml"))
    parser.add_argument("--phase", action="append", help="chỉ chạy phase này (lặp được)")
    parser.add_argument("--cap", type=float, default=30.0, help="credit trong tháng, USD")
    parser.add_argument(
        "--stop-at", type=float, default=29.0, help="ước lượng chạm mức này thì dừng hết, USD"
    )
    parser.add_argument("--state", type=Path, default=Path("logs/modal-session/state.json"))
    parser.add_argument("--log-dir", type=Path, default=Path("logs/modal-session"))
    parser.add_argument("--poll-seconds", type=float, default=60.0)
    parser.add_argument("--billing-seconds", type=float, default=600.0)
    parser.add_argument("--report-seconds", type=float, default=300.0)
    parser.add_argument("--dry-run", action="store_true", help="in kế hoạch, không gọi Modal")
    args = parser.parse_args(argv)

    if args.stop_at > args.cap:
        parser.error("--stop-at phải nhỏ hơn hoặc bằng --cap")
    phases = load_phases(args.jobs)
    if args.phase:
        unknown = set(args.phase) - {p.name for p in phases}
        if unknown:
            parser.error(f"không có phase {sorted(unknown)}")
        phases = [p for p in phases if p.name in args.phase]
    if args.dry_run:
        session = Session(args, phases, print)
        for phase in phases:
            todo = pending_jobs(phase.name, phase.jobs, session.state)
            print(
                f"[{phase.name}] app {phase.app}, song song {phase.concurrency}, "
                f"còn {len(todo)}/{len(phase.jobs)} job"
            )
            for job in todo:
                print(f"  {job.id}: {job.cmd}")
        return EXIT_OK
    if len(os.environ.get("LLM_API_KEY", "")) < 16:
        print("chưa nạp LLM_API_KEY: set -a; . ./.env.modal; set +a", file=sys.stderr)
        return EXIT_CONFIG
    log = Logger(args.log_dir / "session.log")
    session = Session(args, phases, log)

    signal.signal(signal.SIGTERM, _raise_interrupt)
    signal.signal(signal.SIGHUP, _raise_interrupt)
    code = EXIT_OK
    budget_hit = False
    try:
        tracker = _start_tracker(args, log)
        if over_budget(tracker.estimate(), args.stop_at):
            raise BudgetExceededError(
                f"đầu buổi đã dùng {tracker.estimate():.2f} USD, ngưỡng {args.stop_at:.2f}"
            )
        session.guard = Guard(tracker, args.stop_at, args.cap, log, args)
        failed: list[str] = []
        for phase in phases:
            results = session.run_phase(phase)
            failed += [f"{phase.name}/{j}" for j, c in results.items() if c != 0]
        if failed:
            log(f"job lỗi sau 2 lượt: {failed}; xem log trong {args.log_dir}")
            code = EXIT_JOBS_FAILED
    except BudgetExceededError as exc:
        log(f"DỪNG VÌ CHI PHÍ: {exc}. Không mở job mới, đã giết job đang chạy, dừng mọi app.")
        budget_hit = True
        code = EXIT_BUDGET
    except KeyboardInterrupt as exc:
        log(f"bị ngắt ({exc or 'Ctrl+C'}), dọn dẹp")
        code = EXIT_INTERRUPTED
    except Exception as exc:  # lỗi nào cũng phải dọn app rồi mới thoát
        log(f"lỗi: {exc!r}, dọn dẹp")
        code = EXIT_CONFIG
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, _ignore_during_teardown)
        if not session.teardown(every_app=budget_hit):
            code = EXIT_TEARDOWN
        if session.guard is not None:
            log(f"[chi phí] cuối buổi ước lượng {session.guard.tracker.estimate():.2f} USD")
    return code


if __name__ == "__main__":
    sys.exit(main())
