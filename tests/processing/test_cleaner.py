"""Test bước làm sạch HTML: chuẩn hóa NFC, bỏ bảng, giữ nguyên id và class."""

from __future__ import annotations

import unicodedata

from lawrag.processing.cleaner import (
    block_text,
    clean_html,
    dedupe_adjacent,
    normalize_text,
)


def test_normalize_text_puts_vietnamese_into_nfc():
    decomposed = unicodedata.normalize("NFD", "người lao động")
    assert decomposed != "người lao động"
    assert normalize_text(decomposed) == "người lao động"


def test_normalize_text_collapses_nbsp_and_spaces():
    assert normalize_text("Bộ  luật   Lao​ động ") == "Bộ luật Lao động"


def test_clean_html_drops_tables_but_keeps_prov_attributes():
    html = (
        "<table><tr><td>QUỐC HỘI</td></tr></table>"
        '<p id="a-1" class="MsoNormal prov-article">Điều 1. Phạm vi</p>'
        "<p>   </p>"
    )
    soup = clean_html(html)
    assert soup.find("table") is None
    tag = soup.find("p")
    assert tag["id"] == "a-1" and "prov-article" in tag["class"]
    assert len(soup.find_all("p")) == 1  # đoạn rỗng đã bị bỏ


def test_clean_html_can_keep_tables_when_asked():
    assert clean_html("<table><tr><td>x</td></tr></table>", drop_tables=False).find("table")


def test_block_text_turns_br_into_space():
    soup = clean_html("<p>Điều 1.<br>Phạm vi</p>")
    assert block_text(soup.find("p")) == "Điều 1. Phạm vi"


def test_dedupe_adjacent_only_removes_immediate_repeats():
    assert dedupe_adjacent(["a", "a", "b", "a"]) == ["a", "b", "a"]
