"""check_source: kho có thì không hỏi mạng; vbpl.vn có / không có / lỗi."""

from __future__ import annotations

from tests.tools.conftest import FakeGateway

from lawrag.tools.base import ToolContext
from lawrag.tools.check_source import CheckSourceInput, check_source


def test_trong_kho_thi_khong_goi_gateway(ctx) -> None:
    out = check_source(ctx, CheckSourceInput(ref="45/2019/QH14"))
    assert out.status == "in_corpus" and out.document.doc_id == "139264"
    assert ctx.gateway.calls == []


def test_ton_tai_tren_vbpl_nhung_chua_nap(ctx) -> None:
    out = check_source(ctx, CheckSourceInput(ref="Nghị định 145/2020/NĐ-CP"))
    assert out.status == "exists_not_loaded"
    assert [m.doc_id for m in out.matches] == ["152668"]
    assert out.matches[0].url.endswith("x--152668")
    assert ctx.gateway.calls == ["Nghị định 145/2020/NĐ-CP"]


def test_khop_theo_ten_khi_khong_co_so_hieu(ctx) -> None:
    out = check_source(ctx, CheckSourceInput(ref="sở hữu trí tuệ"))
    assert out.status == "exists_not_loaded" and out.matches[0].doc_id == "1"


def test_khong_thay_tren_vbpl(ctx) -> None:
    out = check_source(ctx, CheckSourceInput(ref="Thông tư 99/2031/TT-BNV"))
    assert out.status == "not_found"


def test_khong_co_gateway_hoac_gateway_loi(ctx) -> None:
    no_gateway = ToolContext(settings=ctx.settings, session_factory=ctx.session_factory)
    assert (
        check_source(no_gateway, CheckSourceInput(ref="Nghị định 1/2030/NĐ-CP")).status
        == "unavailable"
    )

    broken = ToolContext(
        settings=ctx.settings,
        session_factory=ctx.session_factory,
        gateway=FakeGateway([], fail=True),
    )
    out = check_source(broken, CheckSourceInput(ref="Nghị định 1/2030/NĐ-CP"))
    assert out.status == "unavailable" and "503" in out.message
