"""Vá công thức bị mất: chèn sau câu neo, fail loud khi câu neo lệch, parser thấy công thức, soát."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest

from lawrag.processing.formula_patches import (
    PATCHES,
    FormulaPatch,
    FormulaPatchError,
    apply_formula_patches,
    embedded_images,
    is_patched,
    main,
    missing_formula_chunks,
)
from lawrag.processing.parser import parse_document

ANCHOR = "Đối với người lao động hưởng lương theo thời gian, tiền lương được tính như sau:"
PATCH = FormulaPatch(
    doc_id="1",
    doc_num="1/2020/NĐ-CP",
    article="5.1",
    anchor=ANCHOR,
    formula="Tiền lương = Lương giờ x Số giờ",
    source_url="https://example.gov.vn/1.pdf",
    source_page="3",
    transcribed_by="test",
)
HTML = (
    '<p class="prov-article">Điều 5. Tiền lương</p>\n'
    f'<p class="prov-clause">1. {ANCHOR}</p>\n'
    '<p class="prov-content"><img src="data:image/png;base64,AAAA"></p>\n'
    '<p class="prov-content">Trong đó: lương giờ theo Điều 4.</p>\n'
    '<p class="prov-clause">2. Khoản khác.</p>'
)


def test_chen_cong_thuc_ngay_sau_doan_neo() -> None:
    out = apply_formula_patches("1", HTML, [PATCH])
    after_anchor = out.split(ANCHOR, 1)[1]
    assert after_anchor.startswith(
        '</p>\n<p class="prov-content">Tiền lương = Lương giờ x Số giờ</p>'
    )
    assert apply_formula_patches("2", HTML, [PATCH]) == HTML  # văn bản khác không đổi


def test_cau_neo_khop_du_khoang_trang_va_dang_unicode() -> None:
    nfd = unicodedata.normalize("NFD", HTML.replace("theo thời gian, ", "theo thời gian,\n   "))
    assert "Lương giờ x Số giờ" in apply_formula_patches("1", nfd, [PATCH])


@pytest.mark.parametrize("html", ["<p>không có câu neo</p>", HTML + HTML])
def test_cau_neo_khong_khop_dung_mot_lan_thi_dung(html: str) -> None:
    with pytest.raises(FormulaPatchError, match="khớp"):
        apply_formula_patches("1", html, [PATCH])


def test_parser_thay_cong_thuc_trong_dieu(monkeypatch) -> None:
    monkeypatch.setattr("lawrag.processing.formula_patches.PATCHES", (PATCH,))
    monkeypatch.setattr(
        "lawrag.processing.parser.apply_formula_patches",
        lambda doc_id, html: apply_formula_patches(doc_id, html, [PATCH]),
    )
    doc = {"id": "1", "documentContent": {"content": HTML}}
    article = parse_document(doc).articles[0]
    assert "Tiền lương = Lương giờ x Số giờ" in article.text
    assert article.text.index("Lương giờ x Số giờ") < article.text.index("Trong đó")


def test_cong_thuc_that_du_truong_va_neo_khop_raw(tmp_path: Path) -> None:
    for p in PATCHES:
        assert p.source_url.startswith("https://") and p.source_page and p.transcribed_by
        assert p.formula.count("(") == p.formula.count(")")
    raw = Path("data/raw/docs/152668.json")
    if not raw.exists():
        pytest.skip("không có data/raw (CI)")
    payload = json.loads(raw.read_text(encoding="utf-8"))
    html = payload.get("data", payload)["documentContent"]["content"]
    out = apply_formula_patches("152668", html)
    assert out.count('<p class="prov-content">Tiền lương làm') == 4


def test_soat_chunk_mat_chu_va_anh_nhung() -> None:
    chunks = [
        {
            "chunk_id": "1:5",
            "doc_id": "1",
            "text": f"{ANCHOR}\nTrong đó: lương giờ",
            "metadata": {},
        },
        {"chunk_id": "1:6", "doc_id": "1", "text": "được tính như sau:", "metadata": {}},
        {"chunk_id": "1:7", "doc_id": "1", "text": "như sau:\na) mục một", "metadata": {}},
    ]
    assert [r["where"] for r in missing_formula_chunks(chunks)] == ["1:5", "1:6"]
    contexts = embedded_images("1", HTML)
    assert len(contexts) == 1 and contexts[0].endswith("được tính như sau:")
    assert is_patched("1", contexts[0], [PATCH])
    assert not is_patched("2", contexts[0], [PATCH])


def test_lenh_soat_ghi_markdown(tmp_path: Path) -> None:
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text(
        json.dumps(
            {
                "chunk_id": "1:5",
                "doc_id": "1",
                "text": "tính như sau:",
                "metadata": {"doc_num": "X"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "1.json").write_text(json.dumps({"documentContent": {"content": HTML}}), "utf-8")
    out = tmp_path / "audit.md"
    assert (
        main(["--audit", "--chunks", str(chunks), "--raw-docs", str(raw), "--out", str(out)]) == 0
    )
    text = out.read_text(encoding="utf-8")
    assert (
        "mất chữ" in text
        and "ảnh nhúng" in text
        and "https://vbpl.vn/van-ban/chi-tiet/x--1" in text
    )
