"""Phiên bản phải được khóa, và client với server Qdrant phải cùng bản phụ.

Ngày 2026-10-23 CI đỏ vì `qdrant-client` không ghim, rồi phát hiện client 1.19 đang gọi server
1.12. Test này chặn ba kiểu trôi đó quay lại: image Docker không ghim phiên bản, dependency có
trong `pyproject.toml` mà thiếu trong `constraints.txt`, và image Qdrant lệch bản phụ với client.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_NAME_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _constraints() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in (ROOT / "constraints.txt").read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            pins[_canonical(name)] = version.strip()
    return pins


def _compose_images() -> list[str]:
    text = (ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")
    return re.findall(r"^\s*image:\s*(\S+)", text, flags=re.MULTILINE)


def test_moi_dependency_cai_o_ci_deu_co_trong_constraints() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    required = [*project["dependencies"], *project["optional-dependencies"]["dev"]]
    pins = _constraints()
    missing = [
        spec for spec in required if _canonical(_NAME_RE.match(spec).group(1)) not in pins
    ]
    assert not missing, f"thiếu trong constraints.txt, chạy make lock: {missing}"


def test_moi_image_docker_deu_ghim_phien_ban() -> None:
    images = _compose_images()
    assert images
    for image in images:
        _, _, tag = image.rpartition(":")
        assert tag and tag != "latest" and re.search(r"\d+\.\d+", tag), (
            f"image chưa ghim tới bản phụ: {image}"
        )


def test_server_qdrant_cung_ban_phu_voi_client() -> None:
    [server] = [i for i in _compose_images() if i.startswith("qdrant/qdrant:")]
    server_minor = re.match(r"v?(\d+\.\d+)", server.split(":", 1)[1]).group(1)
    client_minor = re.match(r"(\d+\.\d+)", _constraints()["qdrant-client"]).group(1)
    assert server_minor == client_minor, (
        f"qdrant-client {client_minor} lệch server {server_minor}: nâng cả hai cùng lúc "
        "(server đi từng bản phụ một, xem docs/huong-dan-chay.md) rồi đẩy index mới"
    )
