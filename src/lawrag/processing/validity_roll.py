"""Cập nhật nhãn hiệu lực cấp văn bản theo ngày thật (`make validity-roll`, deviation #94).

Nhãn `eff_effect` suy từ mã effStatus của nguồn lúc chạy pipeline (`chunker.build_metadata`), không
xét ngày. Kho không được cập nhật hằng ngày, nên văn bản tới ngày có hiệu lực vẫn mang nhãn "chưa có
hiệu lực" và bị bộ lọc loại, văn bản quá ngày hết hiệu lực vẫn được coi là còn dùng. Module này sửa
nhãn tại chỗ, không đổi logic đọc nhãn ở retrieval, tool hay node.

Quy tắc, chỉ cấp văn bản, chỉ dùng ngày nguồn ghi (`eff_from`, `eff_to`; không dùng `eff_to_inferred`),
cùng ranh giới với `retrieval.filters.valid_on`:

- `not_yet_in_force` và `eff_from <= today` -> `in_force`
- `in_force` hoặc `expired_partial` và `eff_to <= today` -> `expired_total`

Hai quy tắc áp nối tiếp (chưa có hiệu lực mà cả hai ngày đã qua thì thành hết hiệu lực). Nhãn khác
(ngưng hiệu lực, không còn phù hợp, mã lạ) giữ nguyên.

Ghi ở hai chỗ: payload `eff_effect` của mọi point có `doc_id` đó trong Qdrant, rồi dòng `documents`
của PostgreSQL (`eff_effect`, `eff_status_name` lấy tên tiếng Việt của nhãn mới trong
`vbpl.vocab.EFF_STATUSES`). `eff_status_code` giữ mã gốc của nguồn để còn đối chiếu, và nhãn gốc luôn
tính lại được từ mã đó, nên mỗi lượt quyết định từ mã gốc chứ không từ nhãn đang lưu: chạy lại là
idempotent, và ghi lại Qdrant cho mọi văn bản cần roll kể cả khi PostgreSQL đã đúng (một lượt
`make index-sync` hay `index-payload` riêng lẻ ghi lại nhãn gốc vào Qdrant thì lượt sau sửa nốt).

Không đụng `data/processed/chunks.jsonl` (processing là hàm thuần; lượt DAG sau tự tính lại nhãn gốc
rồi task `validity_roll` cuối DAG roll lại). Giới hạn: cấp Điều (`article_eff_effect`) không roll; các
trường suy từ nhãn của văn bản khác (`superseded_by_doc_id`, `validity_hint`) giữ giá trị lúc chạy
pipeline; cache truy xuất (khi bật) giữ ứng viên cũ tới hết TTL.

API gọi `roll_in_background` lúc khởi động và mỗi ngày lúc 00:01 giờ Việt Nam khi
`VALIDITY_ROLL_ENABLED=true`. Đánh giá trên kho cố định (v12) thì đặt cờ này `false` cho API chạy chung
kho đó; `run_baseline` không gọi roll.
"""

from __future__ import annotations

import argparse
import logging
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from qdrant_client import QdrantClient, models
from sqlalchemy import Engine, select, update
from sqlalchemy.orm import Session

from lawrag.config import get_settings
from lawrag.storage.db import make_engine
from lawrag.storage.models import Document
from lawrag.storage.qdrant import make_client
from lawrag.vbpl.vocab import EFF_STATUSES, UnknownCodeError, eff_status

log = logging.getLogger(__name__)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DAILY_AT = (0, 1)  # giờ, phút theo giờ Việt Nam
MAX_LISTED = 20

# Tên tiếng Việt của mỗi nhãn, lấy từ mã gốc đầu tiên mang nhãn đó (CHL, HHL, ...)
_EFFECT_NAMES: dict[str, str] = {}
for _status in EFF_STATUSES.values():
    _EFFECT_NAMES.setdefault(_status.effect, _status.label_vi)


def rolled_effect(
    effect: str | None, eff_from: date | None, eff_to: date | None, today: date
) -> str | None:
    """Nhãn hiệu lực cấp văn bản vào ngày `today`, từ nhãn gốc và hai ngày nguồn ghi."""
    if effect == "not_yet_in_force" and eff_from is not None and eff_from <= today:
        effect = "in_force"
    if effect in ("in_force", "expired_partial") and eff_to is not None and eff_to <= today:
        effect = "expired_total"
    return effect


def vn_today(now: datetime | None = None) -> date:
    """Ngày hiện tại theo giờ Việt Nam."""
    return (now or datetime.now(VN_TZ)).astimezone(VN_TZ).date()


@dataclass(frozen=True)
class Roll:
    """Một văn bản có nhãn ngày `today` khác nhãn gốc. `stored` là nhãn đang lưu ở PostgreSQL."""

    doc_id: str
    doc_num: str | None
    base: str
    new: str
    stored: str | None

    @property
    def pending(self) -> bool:
        return self.stored != self.new


def plan_roll(session: Session, today: date) -> list[Roll]:
    """Mọi văn bản mà nhãn ngày `today` khác nhãn gốc suy từ `eff_status_code`."""
    rows = session.execute(
        select(
            Document.doc_id,
            Document.doc_num,
            Document.eff_status_code,
            Document.eff_effect,
            Document.eff_from,
            Document.eff_to,
        ).order_by(Document.doc_id)
    )
    rolls: list[Roll] = []
    for doc_id, doc_num, code, stored, eff_from, eff_to in rows:
        if not code:
            continue
        try:
            base = eff_status(code).effect
        except UnknownCodeError:
            continue
        new = rolled_effect(base, eff_from, eff_to, today)
        if new is not None and new != base:
            rolls.append(Roll(doc_id, doc_num, base, new, stored))
    return rolls


def apply_roll(
    engine: Engine, client: QdrantClient | None, collection: str, rolls: list[Roll]
) -> None:
    """Ghi nhãn mới: Qdrant trước, PostgreSQL sau, để lượt lỗi giữa chừng chạy lại là sửa nốt.

    `client=None` bỏ qua Qdrant (chỉ dùng khi máy không có Qdrant, ví dụ test PostgreSQL).
    """
    if client is not None:
        for roll in rolls:
            client.set_payload(
                collection_name=collection,
                payload={"eff_effect": roll.new},
                points=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="doc_id", match=models.MatchValue(value=roll.doc_id)
                        )
                    ]
                ),
                wait=True,
            )
    with Session(engine) as session, session.begin():
        for roll in rolls:
            if roll.pending:
                session.execute(
                    update(Document)
                    .where(Document.doc_id == roll.doc_id)
                    .values(eff_effect=roll.new, eff_status_name=_EFFECT_NAMES.get(roll.new))
                )


def roll_validity(
    engine: Engine,
    client: QdrantClient | None,
    collection: str,
    *,
    today: date,
    apply: bool = True,
) -> list[Roll]:
    """Tính rồi (khi `apply`) ghi nhãn mới. Trả mọi văn bản cần roll; `pending` là chỗ vừa đổi."""
    with Session(engine) as session:
        rolls = plan_roll(session, today)
    if apply and rolls:
        apply_roll(engine, client, collection, rolls)
    pending = [r for r in rolls if r.pending]
    if pending:
        log.info("roll hiệu lực ngày %s: %d văn bản đổi nhãn", today, len(pending))
    return rolls


def report_lines(rolls: list[Roll], today: date, *, applied: bool) -> list[str]:
    """Số văn bản đổi theo từng quy tắc, kèm số hiệu (tối đa `MAX_LISTED` dòng)."""
    pending = [r for r in rolls if r.pending]
    verb = "đã đổi" if applied else "sẽ đổi (dry-run)"
    lines = [
        f"ngày tham chiếu {today:%d/%m/%Y}: {len(rolls)} văn bản có nhãn khác nhãn gốc, "
        f"{verb} {len(pending)} ở PostgreSQL"
    ]
    counts = Counter((r.stored, r.new) for r in pending)
    for (old, new), count in sorted(counts.items(), key=lambda item: str(item[0])):
        lines.append(f"  {old} -> {new}: {count}")
    for roll in pending[:MAX_LISTED]:
        lines.append(
            f"    {roll.doc_num or '(không số hiệu)'} [{roll.doc_id}] {roll.stored} -> {roll.new}"
        )
    if len(pending) > MAX_LISTED:
        lines.append(f"    ... và {len(pending) - MAX_LISTED} văn bản nữa")
    return lines


def seconds_until_next_run(now: datetime) -> float:
    """Số giây từ `now` tới 00:01 giờ Việt Nam kế tiếp."""
    local = now.astimezone(VN_TZ)
    hour, minute = DAILY_AT
    target = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= local:
        target += timedelta(days=1)
    return (target - local).total_seconds()


def roll_in_background(
    engine: Engine,
    client_factory: Callable[[], QdrantClient],
    collection: str,
    *,
    stop: threading.Event,
    clock: Callable[[], datetime] = lambda: datetime.now(VN_TZ),
) -> threading.Thread:
    """Roll một lần ngay, rồi mỗi ngày lúc 00:01 giờ Việt Nam, tới khi `stop` được set.

    Chạy trong thread nền nên không chặn khởi động API; lỗi (Qdrant, PostgreSQL chưa lên) chỉ log, lượt
    sau thử lại.
    """

    def run() -> None:
        while True:
            try:
                roll_validity(engine, client_factory(), collection, today=vn_today(clock()))
            except Exception:
                log.warning("roll nhãn hiệu lực lỗi, bỏ qua tới lượt sau", exc_info=True)
            if stop.wait(seconds_until_next_run(clock())):
                return

    thread = threading.Thread(target=run, name="validity-roll", daemon=True)
    thread.start()
    return thread


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=None,
        help="ngày tham chiếu YYYY-MM-DD; mặc định hôm nay theo giờ Việt Nam",
    )
    parser.add_argument("--dry-run", action="store_true", help="chỉ in thay đổi, không ghi")
    parser.add_argument("--dsn", default=settings.postgres_dsn, help="mặc định POSTGRES_DSN")
    args = parser.parse_args(argv)

    today = args.today or vn_today()
    engine = make_engine(args.dsn)
    client = None if args.dry_run else make_client(settings.qdrant_url, settings.qdrant_timeout_s)
    rolls = roll_validity(
        engine, client, settings.qdrant_collection, today=today, apply=not args.dry_run
    )
    for line in report_lines(rolls, today, applied=not args.dry_run):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
