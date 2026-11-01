"""Văn bản hướng dẫn suy từ cạnh "Căn cứ ban hành" (mã 3) khi nguồn thiếu cạnh mã 9.

Buổi đo 01/11: 145/2020/NĐ-CP, nghị định hướng dẫn chính của Bộ luật Lao động, chỉ nối với BLLĐ bằng
mã 3 nên `get_related_documents(45/2019/QH14, guidance, in)` không bao giờ trả nó.
"""

from __future__ import annotations

from sqlalchemy.orm import Session
from tests.tools.fakes import make_context

from lawrag.storage.models import DocRelation, Document
from lawrag.tools.get_related_documents import GetRelatedDocumentsInput, get_related_documents
from lawrag.tools.resolve import guidance_doc_ids


def _ctx():
    ctx = make_context()
    with Session(ctx.engine) as s, s.begin():
        s.add_all(
            [
                Document(
                    doc_id="153821",
                    doc_num="01/2022/TT-BLĐTBXH",
                    title="Thông tư số 01/2022/TT-BLĐTBXH Hướng dẫn thi hành một số điều của Bộ luật Lao động về tiền lương",
                    doc_type="Thông tư",
                    eff_effect="in_force",
                ),
                Document(
                    doc_id="8001",
                    doc_num="08/2026/TT-BNV",
                    title="Thông tư số 08/2026/TT-BNV Quy định chi tiết một số điều của Nghị định số 337/2025/NĐ-CP",
                    doc_type="Thông tư",
                    eff_effect="in_force",
                ),
                Document(
                    doc_id="8002",
                    doc_num="99/2025/QĐ-TTg",
                    title="Quyết định 99/2025/QĐ-TTg về tổ chức hội nghị",
                    doc_type="Quyết định",
                    eff_effect="in_force",
                ),
            ]
        )
        for source in ("153821", "8001", "8002"):
            s.add(
                DocRelation(
                    source_doc_id=source,
                    target_doc_id="139264",
                    reference_type=3,
                    label_vi="Căn cứ ban hành",
                    group="open_citation",
                )
            )
    return ctx


def test_can_cu_ban_hanh_co_ten_huong_dan_chinh_van_ban_dich_la_van_ban_huong_dan():
    ctx = _ctx()
    with Session(ctx.engine) as s:
        # 152668 có mã 9 trong kho mẫu; 153821 suy từ mã 3 + tên "Hướng dẫn … Bộ luật Lao động"
        assert guidance_doc_ids(s, "139264") == ["152668", "153821"]


def test_can_cu_ban_hanh_huong_dan_van_ban_khac_hoac_khong_phai_huong_dan_thi_khong_tinh():
    ctx = _ctx()
    with Session(ctx.engine) as s:
        ids = guidance_doc_ids(s, "139264")
    assert "8001" not in ids  # hướng dẫn NĐ 337/2025, chỉ lấy BLLĐ làm căn cứ
    assert "8002" not in ids  # tên không phải quy định chi tiết, hướng dẫn


def test_tool_guidance_tra_ca_van_ban_huong_dan_suy_ra():
    ctx = _ctx()
    r = get_related_documents(
        ctx, GetRelatedDocumentsInput(ref="45/2019/QH14", relation="guidance", direction="in")
    )
    assert [d.doc_num for d in r.related] == ["145/2020/NĐ-CP", "01/2022/TT-BLĐTBXH"]
    assert r.related[1].reference_type == 3 and "suy ra" in r.related[1].label
