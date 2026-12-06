"""Vá công thức bị mất khi nạp văn bản từ vbpl, chép tay từ bản chính thức có ghi nguồn.

Vì sao cần: trong `documentContent.content` của vbpl, công thức (phân số, ngoặc nhọn nhiều dòng) là ảnh
nhúng `<img src="data:image/png;base64,...">` mà `cleaner` bỏ đi, hoặc không có gì cả. Đoạn còn lại
dạng "…được tính như sau: Trong đó: a) …", mô hình không có công thức để dựng phép tính (buổi đo 07/11:
145/2020/NĐ-CP Điều 56, 57, tiền làm việc ban đêm và làm thêm giờ ban đêm).

Cách vá, theo mẫu của `validity_overrides`: mỗi công thức là một `FormulaPatch` đã gõ lại từ văn bản
chính thức (bản PDF đã ký, Công báo), kèm nguồn, trang, người gõ, người duyệt. `parse_document` gọi
`apply_formula_patches` trước khi làm sạch HTML, chèn một đoạn `prov-content` chứa công thức ngay sau
đoạn neo ("…được tính như sau:"), nên chunk, PostgreSQL và tool đọc Điều đều thấy công thức. Raw giữ
nguyên; bỏ một dòng ở đây rồi chạy lại `make process` là trở về như cũ.

Quy tắc khi thêm công thức:
- Chép đúng chữ của văn bản; ngoặc nhọn nhiều dòng viết thành ngoặc tròn, dấu nhân giữ "x" như bản gốc.
- `anchor` là câu nguyên văn của đoạn đứng ngay trước công thức, phải xuất hiện đúng một lần trong
  HTML của văn bản; không khớp hoặc khớp nhiều lần thì dừng (fail loud), không đoán.
- `reviewed_by` trống nghĩa là chưa có người thứ hai đối chiếu với bản gốc; `make formula-audit`
  liệt kê các dòng này.

Soát chỗ còn mất công thức: `python -m lawrag.processing.formula_patches --audit` (`make formula-audit`)
quét chunk có dạng "…tính như sau:" mà theo ngay sau là "Trong đó" hoặc hết đoạn, và mọi ảnh nhúng trong
HTML của các văn bản trong kho, ghi danh sách kèm link vbpl ra file Markdown để nhóm điền tiếp.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import sys
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from lawrag.config import get_settings


@dataclass(frozen=True)
class FormulaPatch:
    """Một công thức chép tay, chèn sau đoạn `anchor` của văn bản `doc_id`."""

    doc_id: str
    doc_num: str
    article: str
    anchor: str
    formula: str
    source_url: str
    source_page: str
    transcribed_by: str
    reviewed_by: str = ""
    note: str = ""


_ND145_PDF = "https://datafiles.chinhphu.vn/cpp/files/vbpq/2020/12/145.signed.pdf"
_GIO_THUC_TRA = "Tiền lương giờ thực trả của công việc đang làm vào ngày làm việc bình thường"
_DON_GIA = "Đơn giá tiền lương sản phẩm của ngày làm việc bình thường"
_BAN_NGAY = (
    "của ngày làm việc bình thường hoặc của ngày nghỉ hằng tuần hoặc của ngày nghỉ lễ, tết, "
    "ngày nghỉ có hưởng lương"
)
_BRACES = "ngoặc nhọn nhiều dòng của bản gốc viết thành ngoặc tròn"
# Bản ký số trên Cổng TTĐT Chính phủ (ký 26/06/2025), bản scan không có lớp chữ, đọc từ ảnh trang.
# vbpl trả 401 cho file gốc; bản đọc ban đầu tải từ hcma.vn trùng từng byte với bản này (md5
# eb62df6b001c14cd23a765497ec3500d, đối chiếu 28/11)
_ND158_PDF = "https://datafiles.chinhphu.vn/cpp/files/vbpq/2025/6/158-ndcp.signed.pdf"
_FRACTION = "phân số của bản gốc viết thành (tử số) / mẫu số"
_MIRROR = (
    "nguồn là bản ký trên datafiles.chinhphu.vn; công thức gõ lại từ ảnh trang, cần người duyệt"
)

PATCHES: tuple[FormulaPatch, ...] = (
    FormulaPatch(
        doc_id="152668",
        doc_num="145/2020/NĐ-CP",
        article="56.1",
        anchor="Đối với người lao động hưởng lương theo thời gian, tiền lương làm việc vào ban đêm "
        "được tính như sau:",
        formula=f"Tiền lương làm việc vào ban đêm = ({_GIO_THUC_TRA} + {_GIO_THUC_TRA} x Mức ít "
        "nhất 30%) x Số giờ làm việc vào ban đêm",
        source_url=_ND145_PDF,
        source_page="42",
        transcribed_by="Claude (Claude Code), 2026-11-07",
        reviewed_by="Người duyệt 1, 2026-11-22",
        note=_BRACES,
    ),
    FormulaPatch(
        doc_id="152668",
        doc_num="145/2020/NĐ-CP",
        article="56.2",
        anchor="Đối với người lao động hưởng lương theo sản phẩm, tiền lương làm việc vào ban đêm "
        "được tính như sau:",
        formula=f"Tiền lương làm việc vào ban đêm = ({_DON_GIA} + {_DON_GIA} x Mức ít nhất 30%) x "
        "Số sản phẩm làm vào ban đêm",
        source_url=_ND145_PDF,
        source_page="42",
        transcribed_by="Claude (Claude Code), 2026-11-07",
        reviewed_by="Người duyệt 1, 2026-11-22",
        note=f"{_BRACES}; HTML vbpl có công thức này dưới dạng ảnh nhúng",
    ),
    FormulaPatch(
        doc_id="152668",
        doc_num="145/2020/NĐ-CP",
        article="57.1",
        anchor="Đối với người lao động hưởng lương theo thời gian, tiền lương làm thêm giờ vào ban "
        "đêm được tính như sau:",
        formula=f"Tiền lương làm thêm giờ vào ban đêm = ({_GIO_THUC_TRA} x Mức ít nhất 150% hoặc "
        f"200% hoặc 300% + {_GIO_THUC_TRA} x Mức ít nhất 30% + 20% x Tiền lương giờ vào ban ngày "
        f"{_BAN_NGAY}) x Số giờ làm thêm vào ban đêm",
        source_url=_ND145_PDF,
        source_page="42",
        transcribed_by="Claude (Claude Code), 2026-11-07",
        reviewed_by="Người duyệt 1, 2026-11-22",
        note=_BRACES,
    ),
    FormulaPatch(
        doc_id="152668",
        doc_num="145/2020/NĐ-CP",
        article="57.2",
        anchor="Đối với người lao động hưởng lương theo sản phẩm, tiền lương làm thêm giờ vào ban "
        "đêm được tính như sau:",
        formula=f"Tiền lương làm thêm giờ vào ban đêm = ({_DON_GIA} x Mức ít nhất 150% hoặc 200% "
        f"hoặc 300% + {_DON_GIA} x Mức ít nhất 30% + 20% x Đơn giá tiền lương sản phẩm vào ban "
        f"ngày {_BAN_NGAY}) x Số sản phẩm làm thêm vào ban đêm",
        source_url=_ND145_PDF,
        source_page="43",
        transcribed_by="Claude (Claude Code), 2026-11-07",
        reviewed_by="Người duyệt 1, 2026-11-22",
        note=_BRACES,
    ),
    FormulaPatch(
        doc_id="178757",
        doc_num="158/2025/NĐ-CP",
        article="23.1",
        anchor="Thời gian hưởng trợ cấp hằng tháng được xác định căn cứ vào thời gian đóng, căn cứ "
        "đóng bảo hiểm xã hội của người lao động và được tính theo công thức sau:",
        formula="Ttt = (Mbq x 2 x N) / TChtxh",
        source_url=_ND158_PDF,
        source_page="23",
        transcribed_by="Claude (Claude Code), 2026-11-28",
        note=f"{_FRACTION}; {_MIRROR}",
    ),
    FormulaPatch(
        doc_id="178757",
        doc_num="158/2025/NĐ-CP",
        article="24.2",
        anchor="mức trợ cấp hằng tháng cao hơn mức trợ cấp hưu trí xã hội được xác định theo "
        "công thức sau:",
        formula="TCtt = TChtxh + ((Ttt - Tdt) x TChtxh) / Tdt",
        source_url=_ND158_PDF,
        source_page="24",
        transcribed_by="Claude (Claude Code), 2026-11-28",
        note=f"{_FRACTION}; {_MIRROR}",
    ),
)


class FormulaPatchError(ValueError):
    """Câu neo của một công thức không khớp đúng một lần trong HTML của văn bản."""


def _anchor_re(anchor: str) -> re.Pattern[str]:
    # Khoảng trắng trong HTML có thể là xuống dòng hay nhiều dấu cách
    parts = [re.escape(p) for p in unicodedata.normalize("NFC", anchor).split()]
    return re.compile(r"\s+".join(parts))


def apply_formula_patches(doc_id: str, html: str, patches: Iterable[FormulaPatch] = PATCHES) -> str:
    """HTML đã chèn công thức của `doc_id`; văn bản không có công thức vá thì trả nguyên `html`.

    Chèn `<p class="prov-content">công thức</p>` ngay sau thẻ `</p>` đóng đoạn chứa câu neo. HTML
    được chuẩn hóa NFC trước khi tìm (cleaner cũng chuẩn hóa NFC nên không đổi kết quả).
    """
    mine = [p for p in patches if p.doc_id == doc_id]
    if not mine:
        return html
    text = unicodedata.normalize("NFC", html)
    for patch in mine:
        matches = list(_anchor_re(patch.anchor).finditer(text))
        if len(matches) != 1:
            raise FormulaPatchError(
                f"{patch.doc_num} Điều {patch.article}: câu neo khớp {len(matches)} lần "
                f"(cần đúng 1): {patch.anchor!r}"
            )
        close = text.find("</p>", matches[0].end())
        if close < 0:
            raise FormulaPatchError(
                f"{patch.doc_num} Điều {patch.article}: không thấy </p> sau câu neo"
            )
        cut = close + len("</p>")
        block = f'\n<p class="prov-content">{html_lib.escape(patch.formula, quote=False)}</p>'
        text = text[:cut] + block + text[cut:]
    return text


# Chunk còn câu dẫn công thức mà ngay sau là "Trong đó" hoặc hết đoạn: công thức đã mất
_MISSING_RE = re.compile(
    r"(?:công thức sau|(?:tính|xác định) như sau)\s*:\s*(?=\n\s*Trong đó|\s*$)", re.IGNORECASE
)
_TAG_RE = re.compile(r"<[^>]+>")
_IMG_RE = re.compile(r"<img\b", re.IGNORECASE)
VBPL_URL = "https://vbpl.vn/van-ban/chi-tiet/x--{doc_id}"


def missing_formula_chunks(chunks: Iterable[dict]) -> list[dict]:
    """Chunk có dấu hiệu mất công thức theo chữ (không cần HTML)."""
    out = []
    for chunk in chunks:
        if _MISSING_RE.search(chunk.get("text") or ""):
            meta = chunk.get("metadata") or {}
            out.append(
                {
                    "kind": "mất chữ",
                    "doc_id": chunk.get("doc_id") or meta.get("doc_id"),
                    "doc_num": meta.get("doc_num"),
                    "eff_effect": meta.get("eff_effect"),
                    "where": chunk.get("chunk_id"),
                }
            )
    return out


def embedded_images(doc_id: str, html: str) -> list[str]:
    """Đoạn chữ đứng ngay trước mỗi ảnh nhúng trong HTML (để biết ảnh thuộc chỗ nào)."""
    out = []
    for match in _IMG_RE.finditer(html or ""):
        before = _TAG_RE.sub(" ", html[max(0, match.start() - 1500) : match.start()])
        context = " ".join(html_lib.unescape(before).split())
        out.append(context[-160:])
    return out


def is_patched(doc_id: str, context: str, patches: Iterable[FormulaPatch] = PATCHES) -> bool:
    """Ảnh hay chunk ở chỗ này đã có công thức vá (câu neo nằm trong đoạn ngữ cảnh)."""
    flat = " ".join(unicodedata.normalize("NFC", context).split())
    return any(p.doc_id == doc_id and " ".join(p.anchor.split())[-60:] in flat for p in patches)


def audit(chunks_path: Path, raw_docs: Path) -> list[dict]:
    """Danh sách chỗ nghi mất công thức trong kho: chunk mất chữ và ảnh nhúng trong HTML."""
    chunks = [json.loads(line) for line in chunks_path.open(encoding="utf-8") if line.strip()]
    rows = missing_formula_chunks(chunks)
    texts = {c["chunk_id"]: c.get("text") or "" for c in chunks}
    for row in rows:
        row["patched"] = is_patched(row["doc_id"], texts.get(row["where"], ""))
    docs = {}
    for chunk in chunks:
        meta = chunk.get("metadata") or {}
        docs.setdefault(chunk.get("doc_id") or meta.get("doc_id"), meta)
    for doc_id, meta in sorted(docs.items(), key=lambda kv: str(kv[1].get("doc_num"))):
        path = raw_docs / f"{doc_id}.json"
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload = payload.get("data", payload)
        content = payload.get("documentContent") or {}
        html = content.get("content") if isinstance(content, dict) else ""
        for context in embedded_images(doc_id, html or ""):
            rows.append(
                {
                    "kind": "ảnh nhúng",
                    "doc_id": doc_id,
                    "doc_num": meta.get("doc_num"),
                    "eff_effect": meta.get("eff_effect"),
                    "where": context,
                    "patched": is_patched(doc_id, context),
                }
            )
    return rows


def render_audit(rows: list[dict], patches: Iterable[FormulaPatch] = PATCHES) -> str:
    """Bảng Markdown: các công thức đã vá, rồi danh sách chỗ còn nghi mất công thức."""
    patches = list(patches)
    lines = [
        "# Soát công thức bị mất khi nạp kho",
        "",
        "Sinh bằng `make formula-audit` (`processing/formula_patches.py`). Mỗi dòng chưa vá: mở link "
        "vbpl, tải bản gốc (PDF/DOC đính kèm, hoặc bản đã ký trên datafiles.chinhphu.vn, Công báo), "
        "gõ lại công thức thành một `FormulaPatch` (câu neo, công thức, nguồn, trang, người gõ), "
        "người khác đối chiếu rồi điền `reviewed_by`. Ảnh nhúng có thể là logo, chữ ký, bảng: chỉ vá "
        "ảnh là công thức.",
        "",
        f"## Đã vá ({len(patches)})",
        "",
        "| Văn bản | Điều.Khoản | Nguồn | Trang | Người gõ | Người duyệt |",
        "|---|---|---|---|---|---|",
    ]
    for p in patches:
        lines.append(
            f"| {p.doc_num} | {p.article} | {p.source_url} | {p.source_page} | {p.transcribed_by} "
            f"| {p.reviewed_by or '**chưa duyệt**'} |"
        )
    todo = [r for r in rows if not r["patched"]]
    in_force = [r for r in todo if r.get("eff_effect") in ("in_force", "expired_partial", None)]
    lines += [
        "",
        f"## Còn nghi mất công thức ({len(todo)} chỗ, {len(in_force)} chỗ thuộc văn bản còn hiệu "
        "lực toàn bộ hoặc một phần)",
        "",
        "| Văn bản | Hiệu lực | Loại | Vị trí (chunk, hoặc chữ ngay trước ảnh) | vbpl |",
        "|---|---|---|---|---|",
    ]
    order = {"in_force": 0, "expired_partial": 1, None: 2}
    for r in sorted(todo, key=lambda r: (order.get(r.get("eff_effect"), 3), str(r["doc_num"]))):
        where = str(r["where"]).replace("|", "/")
        lines.append(
            f"| {r['doc_num']} | {r.get('eff_effect') or '?'} | {r['kind']} | {where} | "
            f"{VBPL_URL.format(doc_id=r['doc_id'])} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--audit", action="store_true", help="soát chỗ nghi mất công thức")
    parser.add_argument(
        "--chunks", type=Path, default=settings.data_dir / "processed" / "chunks.jsonl"
    )
    parser.add_argument("--raw-docs", type=Path, default=settings.data_dir / "raw" / "docs")
    parser.add_argument(
        "--out", type=Path, default=settings.data_dir / "processed" / "formula_audit.md"
    )
    args = parser.parse_args(argv)
    if not args.audit:
        parser.print_help()
        return 0
    if not args.chunks.exists():
        parser.error(f"không thấy {args.chunks}; chạy `make process` trước")
    rows = audit(args.chunks, args.raw_docs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_audit(rows), encoding="utf-8")
    todo = [r for r in rows if not r["patched"]]
    print(
        f"đã vá {len(PATCHES)} công thức ({sum(not p.reviewed_by for p in PATCHES)} chưa duyệt); "
        f"còn {len(todo)} chỗ nghi mất công thức "
        f"({sum(r['kind'] == 'mất chữ' for r in todo)} chunk mất chữ, "
        f"{sum(r['kind'] == 'ảnh nhúng' for r in todo)} ảnh nhúng) -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
