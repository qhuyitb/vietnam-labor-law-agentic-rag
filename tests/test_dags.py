"""Kiểm DAG Airflow mà không cần cài Airflow: đọc hằng STEPS bằng ast rồi đối chiếu Makefile.

DAG chỉ được gọi lại lệnh `make` sẵn có (deviation #26), nên đổi tên hay bỏ một target trong
Makefile mà quên DAG thì test này đỏ. Việc DAG nạp được trong Airflow thật kiểm bằng
`airflow dags list-import-errors` trong container (docs/huong-dan-chay.md).
"""

from __future__ import annotations

import ast
import re
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import jinja2

ROOT = Path(__file__).resolve().parents[1]
DAG_FILE = ROOT / "dags" / "lawrag_data_pipeline.py"


def _steps() -> list[tuple[str, str]]:
    """Giá trị hằng STEPS trong file DAG, đọc tĩnh vì máy dev không cài Airflow."""
    tree = ast.parse(DAG_FILE.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "STEPS"
            and node.value is not None
        ):
            return ast.literal_eval(node.value)
    raise AssertionError(f"không thấy STEPS trong {DAG_FILE.name}")


def _make_targets() -> set[str]:
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    return set(re.findall(r"^([a-z][a-z0-9-]*):", text, flags=re.MULTILINE))


def test_every_dag_step_is_an_existing_make_target() -> None:
    steps = _steps()
    missing = [target for _, target in steps if target not in _make_targets()]
    assert missing == []


def test_dag_runs_the_data_pipeline_in_order_and_embeds_only_the_diff() -> None:
    targets = [target for _, target in _steps()]
    assert targets == [
        "coverage",
        "update-fetch",
        "discover",
        "crawl",
        "process",
        "knowledge",
        "migrate",
        "load-db",
        "index-sync",
        # Sau index-sync, vì bước đó ghi lại payload bằng nhãn gốc (deviation #94)
        "validity-roll",
    ]
    # Chỉ embedding phần chênh lệch (deviation #92); embedding lại cả kho chạy trên GPU thuê.
    assert "index" not in targets and "reindex" not in targets


def _params() -> dict[str, ast.Call]:
    """Các Param trong `params={...}` của DAG, theo tên."""
    tree = ast.parse(DAG_FILE.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg == "params":
            assert isinstance(node.value, ast.Dict)
            return {
                ast.literal_eval(key): value
                for key, value in zip(node.value.keys, node.value.values, strict=True)
            }
    raise AssertionError("không thấy params của DAG")


def _kwarg(call: ast.Call, name: str, namespace: dict | None = None):
    value = next(kw.value for kw in call.keywords if kw.arg == name)
    if isinstance(value, ast.Name) and namespace is not None:
        return namespace[value.id]
    return ast.literal_eval(value)


def _namespace() -> dict:
    """Chạy các hằng và hàm `make_command` của file DAG mà không import Airflow."""
    tree = ast.parse(DAG_FILE.read_text(encoding="utf-8"))
    keep = [
        node
        for node in tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        or (isinstance(node, ast.FunctionDef) and node.name == "make_command")
    ]
    namespace: dict = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(DAG_FILE), "exec"), namespace)
    return namespace


def _render(
    command: str,
    mode: str,
    snapshot_date: str | None = None,
    start: datetime = datetime(2026, 12, 6, 8, 0, tzinfo=UTC),
) -> str:
    """Render template Jinja của lệnh như Airflow, với đúng các biến DAG dùng."""
    return (
        jinja2.Environment(undefined=jinja2.StrictUndefined)
        .from_string(command)
        .render(
            params={"mode": mode, "snapshot_date": snapshot_date},
            dag_run=SimpleNamespace(start_date=start),
            macros=SimpleNamespace(timedelta=timedelta),
        )
    )


def _run(command: str, mode: str, **context) -> subprocess.CompletedProcess:
    """Chạy lệnh bash như Airflow sau khi render, với `make` giả in SNAPSHOT_DATE và tham số."""
    rendered = _render(command, mode, **context)
    return subprocess.run(
        ["bash", "-c", 'make() { echo "$SNAPSHOT_DATE" make "$@"; }; ' + rendered],
        capture_output=True,
        text=True,
        check=False,
    )


def test_snapshot_date_can_be_left_empty_in_the_trigger_form() -> None:
    # Form Airflow gửi ô trống thành None; type chỉ "string" thì không trigger được khi bỏ trống.
    assert "null" in _kwarg(_params()["snapshot_date"], "type")


def test_mode_param_defaults_to_rebuild() -> None:
    call = _params()["mode"]
    assert ast.literal_eval(call.args[0]) == "rebuild"
    assert _kwarg(call, "enum", _namespace()) == ["rebuild", "incremental", "full_check"]


def test_mode_only_steps_exist_and_name_known_modes() -> None:
    ns = _namespace()
    task_ids = {task_id for task_id, _ in ns["STEPS"]}
    assert set(ns["MODE_ONLY"]) <= task_ids
    for modes in ns["MODE_ONLY"].values():
        assert set(modes) <= set(ns["MODES"]) and "rebuild" not in modes


def test_make_command_runs_each_task_only_in_its_modes() -> None:
    ns = _namespace()
    commands = {task_id: ns["make_command"](task_id, target) for task_id, target in ns["STEPS"]}
    update = commands["update"]
    refresh = commands["catalog_refresh"]

    for mode in ("rebuild", "incremental"):
        assert _run(refresh, mode).returncode == ns["SKIP_EXIT_CODE"]
    assert _run(update, "rebuild").returncode == ns["SKIP_EXIT_CODE"]

    out = _run(update, "incremental")
    assert out.returncode == 0 and out.stdout.split() == [
        "2026-12-06",
        "make",
        "-C",
        "/opt/lawrag",
        "update-fetch",
    ]
    assert _run(update, "full_check").stdout.split()[-1] == "ARGS=--full"
    assert _run(refresh, "full_check").stdout.split()[-2:] == ["coverage", "ARGS=--refresh"]
    # task không gắn mode thì chạy ở mọi mode, kể cả rebuild
    assert _run(commands["process"], "rebuild").stdout.split()[-1] == "process"


def test_every_task_gets_the_snapshot_date_of_the_run() -> None:
    # process/knowledge lấy SNAPSHOT_DATE làm "hôm nay" khi suy hiệu lực, nên không được rơi về .env
    ns = _namespace()
    for task_id, target in ns["STEPS"]:
        command = ns["make_command"](task_id, target)
        typed = _run(command, "full_check", snapshot_date="2026-11-30")
        assert typed.stdout.split()[0] == "2026-11-30", task_id


def test_empty_snapshot_date_is_the_run_start_day_in_vietnam_time() -> None:
    ns = _namespace()
    process = ns["make_command"]("process", "process")
    # 18:30 UTC là 01:30 sáng hôm sau ở Việt Nam
    late = datetime(2026, 12, 6, 18, 30, tzinfo=UTC)
    assert _run(process, "rebuild", start=late).stdout.split()[0] == "2026-12-07"
    early = datetime(2026, 12, 6, 16, 59, tzinfo=UTC)
    assert _run(process, "rebuild", start=early).stdout.split()[0] == "2026-12-06"


def test_task_ids_are_valid_airflow_ids() -> None:
    task_ids = [task_id for task_id, _ in _steps()]
    assert len(set(task_ids)) == len(task_ids)
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+", task_id) for task_id in task_ids)
