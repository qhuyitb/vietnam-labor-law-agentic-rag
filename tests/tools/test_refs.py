"""Tách tham chiếu: số hiệu, Điều, Khoản, id nội bộ; chuẩn hóa số hiệu viết lệch."""

from __future__ import annotations

import pytest

from lawrag.tools.refs import expand_abbreviations, normalize_doc_num, parse_ref


@pytest.mark.parametrize(
    "ref, internal, doc_num, partial, article, clause",
    [
        ("139264", "139264", None, None, None, None),
        ("139264:25:2", "139264:25:2", None, None, None, None),
        ("159189:pl1:3", "159189:pl1:3", None, None, None, None),
        ("Điều 25 khoản 2 Bộ luật Lao động 45/2019/QH14", None, "45/2019/QH14", None, "25", "2"),
        ("khoản 3 điều 98 45/2019/QH14", None, "45/2019/QH14", None, "98", "3"),
        ("Nghị định 145/2020 Điều 57", None, None, "145/2020", "57", None),
        ("Quyết định 34/2012/QĐ-TTg", None, "34/2012/QĐ-TTg", None, None, None),
        ("21-LB/TT Điều II", None, None, None, "II", None),
        ("ĐIỀU 25 KHOẢN 2 45/2019/QH14", None, "45/2019/QH14", None, "25", "2"),
        ("nghị định 145/2020/nđ-cp", None, "145/2020/nđ-cp", None, None, None),
        ("điều chỉnh tiền lương", None, None, None, None, None),
        ("dieu 25 khoan 2 45/2019/QH14", None, "45/2019/QH14", None, "25", "2"),
        ("thời gian thử việc", None, None, None, None, None),
    ],
)
def test_parse_ref(ref, internal, doc_num, partial, article, clause):
    p = parse_ref(ref)
    assert (p.internal_id, p.doc_num, p.partial_doc_num, p.article, p.clause) == (
        internal,
        doc_num,
        partial,
        article,
        clause,
    )


def test_normalize_doc_num_matches_how_the_source_and_users_write_numbers():
    assert normalize_doc_num("73/2008/TT- BTC") == normalize_doc_num("73/2008/TT-BTC")
    assert normalize_doc_num("06/2002/TTLT/BLÐTBXH-BTC") == normalize_doc_num(
        "06/2002/TTLT/BLĐTBXH-BTC"
    )
    assert normalize_doc_num("19/2005/TTLT/BLĐTBXH–BTC") == normalize_doc_num(
        "19/2005/TTLT/BLĐTBXH-BTC"
    )
    assert normalize_doc_num("34/2012/qđ-ttg") == normalize_doc_num("34/2012/QĐ-TTg")
    # người gõ không dấu: chỉ dùng để so, số hiệu hiển thị lấy từ cơ sở dữ liệu
    assert normalize_doc_num("145/2020/ND-CP") == normalize_doc_num("145/2020/NĐ-CP")


@pytest.mark.parametrize(
    "text, expanded",
    [
        ("BLLĐ", "Bộ luật Lao động"),
        ("blld", "Bộ luật Lao động"),  # gõ không dấu, chữ thường
        ("Luật BHXH", "Luật Bảo hiểm xã hội"),
        ("Luật ATVSLĐ", "Luật An toàn, vệ sinh lao động"),
        ("NĐ hướng dẫn BLLĐ", "Nghị định hướng dẫn Bộ luật Lao động"),
        ("Bộ luật Lao động", "Bộ luật Lao động"),  # không có viết tắt thì giữ nguyên
        ("BLLĐX", "BLLĐX"),  # chỉ thay cả từ
    ],
)
def test_expand_abbreviations(text, expanded):
    assert expand_abbreviations(text) == expanded
