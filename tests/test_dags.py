"""Kiểm DAG Airflow mà không cần cài Airflow: đọc hằng STEPS bằng ast rồi đối chiếu Makefile.

DAG chỉ được gọi lại lệnh `make` sẵn có (deviation #26), nên đổi tên hay bỏ một target trong
Makefile mà quên DAG thì test này đỏ. Việc DAG nạp được trong Airflow thật kiểm bằng
`airflow dags list-import-errors` trong container (docs/huong-dan-chay.md).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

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
        "discover",
        "crawl",
        "process",
        "knowledge",
        "migrate",
        "load-db",
        "index-sync",
    ]
    # Chỉ embedding phần chênh lệch (deviation #92); embedding lại cả kho chạy trên GPU thuê.
    assert "index" not in targets and "reindex" not in targets


def test_snapshot_date_can_be_left_empty_in_the_trigger_form() -> None:
    # Form Airflow gửi ô trống thành None; type chỉ "string" thì không trigger được khi bỏ trống.
    tree = ast.parse(DAG_FILE.read_text(encoding="utf-8"))
    params = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "Param"
    ]
    assert params
    for call in params:
        kwargs = {kw.arg: ast.literal_eval(kw.value) for kw in call.keywords if kw.arg == "type"}
        assert "null" in kwargs["type"]


def test_task_ids_are_valid_airflow_ids() -> None:
    task_ids = [task_id for task_id, _ in _steps()]
    assert len(set(task_ids)) == len(task_ids)
    assert all(re.fullmatch(r"[A-Za-z0-9_.-]+", task_id) for task_id in task_ids)
