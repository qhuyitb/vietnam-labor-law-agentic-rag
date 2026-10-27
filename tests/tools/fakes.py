"""Kho tri thức mẫu trên SQLite cho test các tool: vài văn bản, Điều, Khoản dựng thẳng bằng ORM."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from lawrag.storage.models import (
    Article,
    ArticleStatus,
    Base,
    Clause,
    Definition,
    DocRelation,
    Document,
    ExternalDocument,
)
from lawrag.tools.base import ToolContext


def make_engine_with_corpus() -> Engine:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as s, s.begin():
        s.add_all(
            [
                Document(
                    doc_id="139264",
                    doc_num="45/2019/QH14",
                    title="Bộ luật Lao động",
                    doc_type="Bộ luật",
                    issue_date=date(2019, 11, 20),
                    eff_from=date(2021, 1, 1),
                    eff_effect="expired_partial",
                    source_url="https://vbpl.vn/van-ban/chi-tiet?id=139264",
                ),
                Document(
                    doc_id="34095",
                    doc_num="27/2014/NĐ-CP",
                    title="Nghị định 27/2014/NĐ-CP về lao động là người giúp việc gia đình",
                    doc_type="Nghị định",
                    eff_effect="in_force",
                    eff_status_code="CHL",
                    eff_status_name="Còn hiệu lực",
                    superseded_by_doc_id="152668",
                    eff_to_inferred=date(2021, 2, 1),
                    eff_to_inferred_by="152668",
                    replaced_directly_by_doc_id="152668",
                    validity_conflict=True,
                    validity_conflict_note="ghi còn hiệu lực nhưng đã có văn bản bãi bỏ hoặc thay thế (152668)",
                ),
                Document(
                    doc_id="152668",
                    doc_num="145/2020/NĐ-CP",
                    title="Nghị định 145/2020/NĐ-CP",
                    doc_type="Nghị định",
                    eff_effect="expired_partial",
                    eff_from=date(2021, 2, 1),
                ),
                # Nguồn viết lệch: "Ð" (U+00D0) và dấu cách
                Document(
                    doc_id="27000",
                    doc_num="73/2008/TT- BTC",
                    title="Thông tư 73/2008",
                    eff_effect="in_force",
                ),
                Document(doc_id="7000", doc_num="06/2002/TTLT/BLÐTBXH-BTC", title="TTLT 06/2002"),
                # Hai văn bản cùng tiền tố 145/2020
                Document(doc_id="9001", doc_num="145/2020/QĐ-TTg", title="Quyết định 145/2020"),
            ]
        )
        s.add_all(
            [
                Article(
                    article_id="139264:24",
                    doc_id="139264",
                    number="24",
                    title="Thỏa thuận thử việc",
                    text="Điều 24. Thỏa thuận thử việc\n1. Người sử dụng lao động và người lao động có thể thỏa thuận nội dung thử việc.",
                    order_index=24,
                    context_string="Bộ luật Lao động > Chương III > Điều 24. Thỏa thuận thử việc",
                ),
                Article(
                    article_id="139264:25",
                    doc_id="139264",
                    number="25",
                    title="Thời gian thử việc",
                    text=(
                        "Điều 25. Thời gian thử việc\n1. Không quá 180 ngày đối với người quản lý.\n"
                        "2. Không quá 60 ngày đối với chức danh cần trình độ cao đẳng trở lên."
                    ),
                    order_index=25,
                    context_string="Bộ luật Lao động > Chương III > Điều 25. Thời gian thử việc",
                ),
                Article(
                    article_id="139264:26",
                    doc_id="139264",
                    number="26",
                    title="Tiền lương thử việc",
                    text="Điều 26. Tiền lương thử việc\nÍt nhất bằng 85% mức lương của công việc đó.",
                    order_index=26,
                ),
                Article(
                    article_id="139264:35",
                    doc_id="139264",
                    number="35",
                    title="Quyền đơn phương chấm dứt hợp đồng lao động của người lao động",
                    text="Điều 35. ...\n1. Báo trước.\n2. Không cần báo trước.",
                    order_index=35,
                ),
                Article(
                    article_id="34095:5",
                    doc_id="34095",
                    number="5",
                    title="Hợp đồng lao động",
                    text="Điều 5. Hợp đồng lao động với người giúp việc gia đình",
                    order_index=5,
                ),
            ]
        )
        s.add_all(
            [
                Clause(
                    clause_id="139264:25:1",
                    article_id="139264:25",
                    doc_id="139264",
                    number="1",
                    text="1. Không quá 180 ngày đối với người quản lý.",
                    order_index=1,
                ),
                Clause(
                    clause_id="139264:25:2",
                    article_id="139264:25",
                    doc_id="139264",
                    number="2",
                    text="2. Không quá 60 ngày đối với chức danh cần trình độ cao đẳng trở lên.",
                    order_index=2,
                ),
                # Khóa Khoản do loader sinh không phải lúc nào cũng là số Khoản ("idx1", "2@5")
                Clause(
                    clause_id="139264:24:idx1",
                    article_id="139264:24",
                    doc_id="139264",
                    number="1",
                    text="1. Người sử dụng lao động và người lao động có thể thỏa thuận nội dung thử việc.",
                    order_index=1,
                ),
                Clause(
                    clause_id="139264:35:2",
                    article_id="139264:35",
                    doc_id="139264",
                    number="2",
                    text="2. Không cần báo trước.",
                    order_index=2,
                    eff_effect="expired_total",
                ),
            ]
        )
    with Session(engine) as s, s.begin():
        s.add_all(
            [
                Definition(
                    term="người lao động",
                    term_normalized="nguoi lao dong",
                    definition="Là người làm việc cho người sử dụng lao động theo thỏa thuận.",
                    doc_id="139264",
                    article_id="139264:24",
                    clause_number="1",
                ),
                Definition(
                    term="thử việc",
                    term_normalized="thu viec",
                    definition="Là việc làm thử công việc trong thời gian do hai bên thỏa thuận.",
                    doc_id="139264",
                    article_id="139264:24",
                    clause_number="1",
                ),
                # NĐ 145/2020 thay thế NĐ 27/2014 (mã 12); một luật ngoài kho sửa đổi BLLĐ (mã 10)
                DocRelation(
                    source_doc_id="152668",
                    target_doc_id="34095",
                    reference_type=12,
                    label_vi="Văn bản được thay thế",
                    group="genealogy",
                ),
                DocRelation(
                    source_doc_id="179262",
                    target_doc_id="139264",
                    reference_type=10,
                    label_vi="Văn bản được sửa đổi bổ sung",
                    group="genealogy",
                ),
                DocRelation(
                    source_doc_id="152668",
                    target_doc_id="139264",
                    reference_type=9,
                    label_vi="Văn bản được quy định chi tiết, hướng dẫn thi hành",
                    group="genealogy",
                ),
                # Văn bản ngoài kho: chỉ có tên và số hiệu lấy từ /diagram
                ExternalDocument(
                    doc_id="179262",
                    name="Luật số 28/2018/QH14 sửa đổi, bổ sung một số điều của 11 luật",
                    doc_num="28/2018/QH14",
                ),
                ArticleStatus(
                    doc_id="139264",
                    article_id="139264:35",
                    provision_text="Khoản 2, Điều 35",
                    status_code="HHL1P3",
                    effect="expired_total",
                    event_date=date(2022, 1, 1),
                    source_doc_id="179262",
                    source="history",
                ),
            ]
        )
    return engine


def make_context() -> ToolContext:
    return ToolContext(engine=make_engine_with_corpus())
