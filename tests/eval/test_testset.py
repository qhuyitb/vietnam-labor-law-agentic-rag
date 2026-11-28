"""Bộ kiểm thử: đọc bảng của người viết, quy tắc từng nhóm, nối nhãn với kho."""

from __future__ import annotations

from datetime import date

import pytest
from tests.retrieval.fakes import make_chunk

from lawrag.eval.testset import (
    CorpusIndex,
    assign_split,
    check,
    check_variants,
    chunk_matches,
    from_csv_row,
    parse_refs,
    read_questions,
    write_questions,
)

SNAPSHOT = date(2026, 10, 1)


def row(**kw) -> dict[str, str]:
    base = {
        "id": "q1-01",
        "nhom": "1",
        "cau_hoi": "Thời gian thử việc tối đa là bao lâu?",
        "dieu_khoan_dung": "45/2019/QH14 Điều 25",
        "dap_an_mau": "Không quá 180 ngày với người quản lý doanh nghiệp.",
        "gia_tri_so": "",
        "don_vi": "",
        "route_ky_vong": "truy xuất",
        "co_can_cu": "có",
        "thoi_diem": "",
        "nguoi_viet": "A",
        "nguoi_duyet": "B",
        "ghi_chu": "",
    }
    base.update(kw)
    return base


def test_parse_refs_reads_documents_articles_clauses_and_roman_sections():
    refs = parse_refs("45/2019/QH14 Điều 98 Khoản 3; 145/2020/NĐ-CP Điều 57; 21-LB/TT Mục II")
    assert [(r.doc_num, r.article, r.clause) for r in refs] == [
        ("45/2019/QH14", "98", "3"),
        ("145/2020/NĐ-CP", "57", None),
        ("21-LB/TT", "II", None),
    ]
    with pytest.raises(ValueError, match="không đọc được"):
        parse_refs("Bộ luật Lao động")


def test_csv_row_becomes_a_question_with_route_split_and_reviewer():
    q = from_csv_row(row(id="Q1-01"), SNAPSHOT)
    assert q.id == "q1-01" and q.expected_route == "retrieve" and q.is_retrieval_case
    assert q.split == assign_split("q1-01") and q.reviewed_by == ["B"]


def test_group_rules_reject_inconsistent_rows():
    with pytest.raises(ValueError, match="ít nhất hai"):
        from_csv_row(row(id="q2-01", nhom="2"), SNAPSHOT)
    with pytest.raises(ValueError, match="gia_tri_so"):
        from_csv_row(row(id="q5-01", nhom="5"), SNAPSHOT)
    refuse = from_csv_row(
        row(id="q4-01", nhom="4", dieu_khoan_dung="", route_ky_vong="từ chối"), SNAPSHOT
    )
    no_basis = from_csv_row(
        row(id="q4-05", nhom="4", dieu_khoan_dung="", co_can_cu="không"), SNAPSHOT
    )
    assert not refuse.is_retrieval_case and not no_basis.is_retrieval_case


def test_numeric_answer_accepts_thousand_separators():
    q = from_csv_row(row(id="q5-01", nhom="5", gia_tri_so="2.307.692", don_vi="đồng"), SNAPSHOT)
    assert q.numeric_answer is not None and q.numeric_answer.value == 2307692


def test_labels_resolve_against_the_corpus_and_report_what_is_missing():
    index = CorpusIndex.from_chunks(
        [
            make_chunk(
                "1",
                "25",
                "Điều 25. Thời gian thử việc\n1. Không quá 180 ngày",
                doc_num="45/2019/QH14",
            ),
            make_chunk(
                "1", "98", "3. Làm thêm giờ vào ban đêm", clause="3", doc_num="45/2019/QH14"
            ),
        ]
    )
    good = from_csv_row(row(dieu_khoan_dung="45/2019/QH14 Điều 25 Khoản 1"), SNAPSHOT)
    bad = from_csv_row(row(id="q1-02", dieu_khoan_dung="45/2019/QH14 Điều 99"), SNAPSHOT)
    missing = from_csv_row(row(id="q1-03", dieu_khoan_dung="1/2020/NĐ-CP Điều 1"), SNAPSHOT)
    errors = check([good, bad, missing], index)
    assert len(errors) == 2
    assert "Điều/mục 99" in errors[0] and "không có văn bản" in errors[1]


def test_a_clause_label_matches_its_clause_chunk_or_the_whole_article():
    ref = parse_refs("45/2019/QH14 Điều 98 Khoản 3")[0]
    whole = make_chunk("1", "98", "Điều 98\n1. ...\n2. ...\n3. ...", doc_num="45/2019/QH14")
    clause3 = make_chunk("1", "98", "3. ...", clause="3", doc_num="45/2019/QH14")
    clause2 = make_chunk("1", "98", "2. ...", clause="2", doc_num="45/2019/QH14")
    assert chunk_matches(whole, ref, "1") and chunk_matches(clause3, ref, "1")
    assert not chunk_matches(clause2, ref, "1") and not chunk_matches(whole, ref, "2")


def test_a_clause_label_does_not_match_a_lead_chunk_or_a_piece_without_that_clause():
    # Chunk đoạn dẫn `:dau` và mảnh `~i` không gắn số Khoản nhưng không chứa Khoản được hỏi
    ref = parse_refs("45/2019/QH14 Điều 98 Khoản 3")[0]
    lead = make_chunk("1", "98", "Người lao động được trả lương như sau:", doc_num="45/2019/QH14")
    piece = make_chunk("1", "98", "1. ...\n2. ...", doc_num="45/2019/QH14")
    assert not chunk_matches(lead, ref, "1") and not chunk_matches(piece, ref, "1")
    article_ref = parse_refs("45/2019/QH14 Điều 98")[0]
    assert chunk_matches(lead, article_ref, "1")


def _variant_pair(**variant_kw):
    base = from_csv_row(row(id="q1-16"), SNAPSHOT)
    variant = from_csv_row(
        row(
            id="q1-16v", bien_the_cua="q1-16", cau_hoi="NLĐ thử việc tối đa bao lâu?", **variant_kw
        ),
        SNAPSHOT,
    )
    return base, variant


def test_variant_column_sets_variant_of_and_shares_split_with_the_original():
    base, variant = _variant_pair()

    assert variant.variant_of == "q1-16" and variant.is_variant
    assert not base.is_variant and base.variant_of is None
    # split theo câu gốc chứ không băm id "q1-16v"
    assert variant.split == base.split == assign_split("q1-16")


def test_variant_id_and_column_must_agree():
    with pytest.raises(ValueError, match="q1-16v"):
        from_csv_row(row(id="q1-16v"), SNAPSHOT)  # đuôi v mà thiếu cột bien_the_cua
    with pytest.raises(ValueError, match="q1-42"):
        from_csv_row(row(id="q1-42", bien_the_cua="q1-16"), SNAPSHOT)  # id không phải q1-16v


def test_check_variants_accepts_a_faithful_copy_of_the_original():
    base, variant = _variant_pair()
    assert check_variants([base, variant]) == []


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"dieu_khoan_dung": "45/2019/QH14 Điều 26"}, "gold"),
        ({"thoi_diem": "2024-07-01"}, "as_of"),
        (
            {"route_ky_vong": "hỏi lại", "chi_tiet_thieu": "x", "tra_loi_bo_sung": "y"},
            "expected_route",
        ),
    ],
)
def test_check_variants_reports_a_label_that_differs_from_the_original(override, field):
    base, variant = _variant_pair(**override)
    errors = check_variants([base, variant])
    assert any("q1-16v" in e and field in e and "q1-16" in e for e in errors), errors


def test_check_variants_reports_missing_or_variant_original_and_other_split():
    base, variant = _variant_pair()
    assert any("không có trong bảng" in e for e in check_variants([variant]))
    nested = variant.model_copy(update={"id": "q1-16vv", "variant_of": "q1-16v"})
    assert any("cũng là biến thể" in e for e in check_variants([base, variant, nested]))
    other_split = variant.model_copy(update={"split": "test" if base.split == "dev" else "dev"})
    assert any("split khác" in e for e in check_variants([base, other_split]))


def test_check_includes_the_variant_checks():
    base, variant = _variant_pair(dieu_khoan_dung="45/2019/QH14 Điều 26")
    index = CorpusIndex.from_chunks([])
    assert any("khác câu gốc" in e for e in check([base, variant], index))


def test_read_questions_skips_variants_unless_asked(tmp_path):
    base, variant = _variant_pair()
    path = tmp_path / "questions.jsonl"
    write_questions(path, [base, variant])

    assert [q.id for q in read_questions(path)] == ["q1-16"]
    assert [q.id for q in read_questions(path, include_variants=True)] == ["q1-16", "q1-16v"]


def test_hitl_row_reads_missing_detail_and_reply():
    q = from_csv_row(
        row(
            id="h1-01",
            cau_hoi="Mức lương tối thiểu vùng tôi được hưởng là bao nhiêu?",
            dieu_khoan_dung="293/2025/NĐ-CP Điều 3",
            route_ky_vong="hỏi lại",
            chi_tiet_thieu="vùng; tỉnh; thành phố; nơi làm việc",
            tra_loi_bo_sung="Tôi làm ở quận Cầu Giấy, Hà Nội",
        ),
        date(2026, 1, 1),
    )
    assert q.expected_route == "clarify" and q.missing_detail[0] == "vùng"
    assert q.clarify_reply == "Tôi làm ở quận Cầu Giấy, Hà Nội"


def test_hitl_rows_need_h_id_detail_reply_and_gold():
    def make(**kw):
        base = dict(
            id="h1-01",
            route_ky_vong="hỏi lại",
            chi_tiet_thieu="vùng",
            tra_loi_bo_sung="Hà Nội",
        )
        return from_csv_row(row(**{**base, **kw}), date(2026, 1, 1))

    for bad in (
        {"chi_tiet_thieu": ""},
        {"tra_loi_bo_sung": ""},
        {"dieu_khoan_dung": ""},
    ):
        with pytest.raises(ValueError):
            make(**bad)
    with pytest.raises(ValueError):  # id h nhưng route không phải hỏi lại
        from_csv_row(row(id="h1-02"), date(2026, 1, 1))


def test_force_split_gan_cung_split_cho_moi_cau():
    from lawrag.eval.testset import force_split

    qs = [from_csv_row(row(id=f"q1-{i:02d}"), SNAPSHOT) for i in range(1, 30)]
    assert {q.split for q in qs} == {"dev", "test"}  # chia theo id thì có cả hai
    assert {q.split for q in force_split(qs, "test")} == {"test"}
