"""`make langfuse-check` chạy offline bằng client Langfuse giả; không in khóa ra màn hình."""

from __future__ import annotations

import pytest
from tests.agent.fakes import settings

from lawrag.agent import langfuse_check


class FakeLangfuse:
    """Ghi lại tham số dựng client và trả kết quả auth_check định sẵn."""

    calls: list[dict] = []
    result: bool | Exception = True

    def __init__(self, **kwargs) -> None:  # noqa: ANN003
        FakeLangfuse.calls.append(kwargs)

    def auth_check(self) -> bool:
        if isinstance(FakeLangfuse.result, Exception):
            raise FakeLangfuse.result
        return FakeLangfuse.result


@pytest.fixture(autouse=True)
def fake_client(monkeypatch: pytest.MonkeyPatch):
    FakeLangfuse.calls = []
    FakeLangfuse.result = True
    monkeypatch.setattr(langfuse_check, "_client_class", lambda: FakeLangfuse)
    return FakeLangfuse


def test_thieu_khoa_thi_ma_1_va_khong_goi_mang(capsys) -> None:
    code = langfuse_check.main(settings(langfuse_public_key="", langfuse_secret_key="sk"))
    assert code == 1 and FakeLangfuse.calls == []
    assert "LANGFUSE_PUBLIC_KEY" in capsys.readouterr().out


def test_khoa_dung_thi_ma_0_va_khong_in_khoa(capsys) -> None:
    code = langfuse_check.main(
        settings(langfuse_public_key="pk-lf-abc", langfuse_secret_key="sk-lf-xyz")
    )
    out = capsys.readouterr().out
    assert code == 0 and "OK" in out
    assert "sk-lf-xyz" not in out and "pk-lf-abc" not in out
    assert FakeLangfuse.calls[0]["public_key"] == "pk-lf-abc"
    assert FakeLangfuse.calls[0]["host"] == settings().langfuse_host


def test_khoa_sai_thi_ma_2(capsys) -> None:
    FakeLangfuse.result = False
    code = langfuse_check.main(settings(langfuse_public_key="pk", langfuse_secret_key="sk"))
    assert code == 2 and "vùng" in capsys.readouterr().out


def test_loi_mang_thi_ma_2_voi_thong_bao(capsys) -> None:
    FakeLangfuse.result = ConnectionError("tắt mạng")
    code = langfuse_check.main(settings(langfuse_public_key="pk", langfuse_secret_key="sk"))
    assert code == 2 and "tắt mạng" in capsys.readouterr().out
