"""DAG điều phối pipeline dữ liệu (deviation #26).

Mỗi task gọi lại đúng một lệnh `make` sẵn có trong repo, logic vẫn ở `src/lawrag/`, nên mọi bước
vẫn chạy tay được ngoài Airflow. Thứ tự giống mục 2–3 của `docs/huong-dan-chay.md`:

    discover -> crawl -> process -> knowledge -> migrate -> load-db -> index-sync

Bước cuối `index-sync` (deviation #92) chỉ embedding trên CPU các chunk mới hoặc đổi chữ, xóa point
không còn trong chunks.jsonl, rồi ghi lại payload; lượt chỉ đổi metadata không nạp mô hình. Quá
2.000 chunk phải embedding (thường do đổi parser/chunker; cả kho trên CPU mất hơn 9 giờ) thì task
dừng mà không ghi gì; lúc đó embedding lại bằng `make index` trên GPU thuê theo runbook rồi Clear
task này.

Không lập lịch: trigger tay khi muốn cập nhật kho. Các bước đều chạy lại được (crawl resume,
processing là hàm thuần, load-db ghi đè, index-sync chỉ làm phần còn lệch), nên task lỗi thì sửa
rồi Clear task đó.
"""

from __future__ import annotations

from datetime import datetime

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG, Param

REPO_DIR = "/opt/lawrag"

# (task_id, target make). Thứ tự là thứ tự chạy; test kiểm mọi target có trong Makefile.
STEPS: list[tuple[str, str]] = [
    ("discover", "discover"),
    ("crawl", "crawl"),
    ("process", "process"),
    ("knowledge", "knowledge"),
    ("migrate", "migrate"),
    ("load_db", "load-db"),
    ("index_sync", "index-sync"),
]

# Hai bước gọi vbpl.vn ghi ngày snapshot vào dữ liệu thô; để trống thì dùng SNAPSHOT_DATE của .env.
SNAPSHOT_TARGETS = {"discover", "crawl"}
SNAPSHOT_PREFIX = (
    "{% if params.snapshot_date %}SNAPSHOT_DATE={{ params.snapshot_date }} {% endif %}"
)


def make_command(target: str) -> str:
    """Lệnh bash cho một target, có gắn SNAPSHOT_DATE ở các bước thu thập."""
    prefix = SNAPSHOT_PREFIX if target in SNAPSHOT_TARGETS else ""
    return f"{prefix}make -C {REPO_DIR} {target}"


with DAG(
    dag_id="lawrag_data_pipeline",
    description="vbpl.vn -> data/raw -> chunks -> PostgreSQL + payload Qdrant",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    params={
        # Form gửi ô bỏ trống thành None, nên phải cho phép "null", không thì ô thành bắt buộc.
        "snapshot_date": Param(
            None,
            type=["null", "string"],
            format="date",
            description="Ngày snapshot YYYY-MM-DD cho discover/crawl; trống = SNAPSHOT_DATE trong .env",
        )
    },
    tags=["lawrag", "data"],
) as dag:
    previous = None
    for task_id, target in STEPS:
        task = BashOperator(task_id=task_id, bash_command=make_command(target))
        if previous is not None:
            previous >> task
        previous = task
