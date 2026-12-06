"""DAG điều phối pipeline dữ liệu (deviation #26).

Mỗi task gọi lại đúng một lệnh `make` sẵn có trong repo, logic vẫn ở `src/lawrag/`, nên mọi bước
vẫn chạy tay được ngoài Airflow. Thứ tự giống mục 2–3 của `docs/huong-dan-chay.md`:

    catalog_refresh -> update -> discover -> crawl -> process -> knowledge -> migrate -> load-db
    -> index-sync

Tham số Trigger `mode` (deviation #93):
- `rebuild` (mặc định): dựng lại kho từ `data/raw` đã có; không hỏi nguồn về văn bản đã tải
  (discover dùng diagram đã cache, crawl bỏ qua văn bản đã có raw). Hai task đầu bị skip.
- `incremental`: `make update-fetch` hỏi nguồn có gì đăng mới hoặc đăng lại từ lần trước (theo
  `publicDate`), tải văn bản trong kho bị đăng lại hoặc bị văn bản mới tác động; văn bản lao động mới
  thành điểm xuất phát của discover. Vài phút khi cập nhật thường xuyên.
- `full_check`: tải lại toàn bộ danh mục (`make coverage ARGS=--refresh`), rồi `update-fetch
  ARGS=--full` tải lại thêm doc, history, diagram của cả kho (khoảng 7 nghìn request, 35–60 phút);
  bắt cả thay đổi mà nguồn không đăng lại văn bản.
Task bị skip trả mã 99 (`skip_on_exit_code`); mọi task dùng `trigger_rule=none_failed` nên chuỗi đi
tiếp sau task skip nhưng vẫn dừng khi có task lỗi.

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
    ("catalog_refresh", "coverage"),
    ("update", "update-fetch"),
    ("discover", "discover"),
    ("crawl", "crawl"),
    ("process", "process"),
    ("knowledge", "knowledge"),
    ("migrate", "migrate"),
    ("load_db", "load-db"),
    ("index_sync", "index-sync"),
]

MODES = ["rebuild", "incremental", "full_check"]
# Task chỉ chạy ở một số mode: task_id -> {mode: biến make thêm vào}; mode khác thì skip.
MODE_ONLY: dict[str, dict[str, str]] = {
    "catalog_refresh": {"full_check": "ARGS=--refresh"},
    "update": {"incremental": "", "full_check": "ARGS=--full"},
}
SKIP_EXIT_CODE = 99

# Các bước gọi vbpl.vn ghi ngày snapshot vào dữ liệu thô; để trống thì dùng SNAPSHOT_DATE của .env.
SNAPSHOT_TARGETS = {"discover", "crawl", "update-fetch"}
SNAPSHOT_PREFIX = (
    "{% if params.snapshot_date %}SNAPSHOT_DATE={{ params.snapshot_date }} {% endif %}"
)


def make_command(task_id: str, target: str) -> str:
    """Lệnh bash cho một task: gắn SNAPSHOT_DATE ở các bước thu thập, chọn theo `mode` nếu cần."""
    prefix = SNAPSHOT_PREFIX if target in SNAPSHOT_TARGETS else ""
    command = f"{prefix}make -C {REPO_DIR} {target}"
    modes = MODE_ONLY.get(task_id)
    if modes is None:
        return command
    # `mode` đã được Param kiểm theo enum nên chèn thẳng vào case là an toàn
    branches = " ".join(
        f"{mode}) {command}{' ' + extra if extra else ''} ;;" for mode, extra in modes.items()
    )
    skip = f'*) echo "skipped in mode {{{{ params.mode }}}}"; exit {SKIP_EXIT_CODE} ;;'
    return f'case "{{{{ params.mode }}}}" in {branches} {skip} esac'


with DAG(
    dag_id="lawrag_data_pipeline",
    description="vbpl.vn -> data/raw -> chunks -> PostgreSQL + payload Qdrant",
    schedule=None,
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    params={
        "mode": Param(
            "rebuild",
            type="string",
            enum=MODES,
            description="rebuild: từ data/raw đã có; incremental: hỏi nguồn phần đổi từ lần "
            "trước; full_check: tải lại danh mục và cả kho (chậm)",
        ),
        # Form gửi ô bỏ trống thành None, nên phải cho phép "null", không thì ô thành bắt buộc.
        "snapshot_date": Param(
            None,
            type=["null", "string"],
            format="date",
            description="Ngày snapshot YYYY-MM-DD cho discover/crawl; trống = SNAPSHOT_DATE trong .env",
        ),
    },
    tags=["lawrag", "data"],
) as dag:
    previous = None
    for task_id, target in STEPS:
        task = BashOperator(
            task_id=task_id,
            bash_command=make_command(task_id, target),
            skip_on_exit_code=SKIP_EXIT_CODE,
            trigger_rule="none_failed",
        )
        if previous is not None:
            previous >> task
        previous = task
