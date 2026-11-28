"""Phạm vi thẻ công thức (`agent/formula_scope.py`): tầng 1 theo luật lõi và cạnh mã 3/9, ứng viên theo
dấu hiệu phép tính, giữ nhãn khi chạy lại, độ phủ nhãn A."""

from __future__ import annotations

from lawrag.agent.formula_scope import ScopeRow, coverage, merge_labels, scan, tier1_docs


def chunk(doc_id: str, doc_num: str, article: str, text: str, **meta: object) -> dict:
    base = {
        "doc_id": doc_id,
        "doc_num": doc_num,
        "doc_title": f"Văn bản {doc_num}",
        "article_number": article,
        "eff_effect": "in_force",
        "superseded_by_doc_id": None,
        "repealed_by_doc_id": None,
        "article_eff_effect": None,
    }
    return {"chunk_id": f"{doc_id}:{article}", "text": text, "metadata": {**base, **meta}}


LAW = chunk("1", "45/2019/QH14", "22", "Cứ đủ 05 năm làm việc thì được tăng thêm 01 ngày.")
DECREE = chunk("2", "10/2030/NĐ-CP", "3", "Mức hưởng bằng 65% tiền lương.")
ARMY = chunk("3", "11/2030/TT-BQP", "4", "Hưởng 70% tiền lương.", doc_title="Thông tư về quân nhân")
OTHER = chunk("4", "12/2030/NĐ-CP", "5", "Phạt 30% giá trị.")
EXPIRED = chunk("5", "13/2010/NĐ-CP", "6", "Hưởng 50%.", eff_effect="expired_total")
PLAIN = chunk("2", "10/2030/NĐ-CP", "4", "Người sử dụng lao động phải thông báo.")
RELATIONS = [
    {"source_doc_id": "2", "target_doc_id": "1", "reference_type": 3},
    {"source_doc_id": "3", "target_doc_id": "1", "reference_type": 9},
    {"source_doc_id": "5", "target_doc_id": "1", "reference_type": 9},
    {"source_doc_id": "4", "target_doc_id": "1", "reference_type": 4},
]
CHUNKS = [LAW, DECREE, ARMY, OTHER, EXPIRED, PLAIN]


def test_tier1_luat_loi_va_van_ban_noi_bang_ma_3_9() -> None:
    metas = {c["metadata"]["doc_id"]: c["metadata"] for c in CHUNKS}
    # đối tượng đặc thù, cạnh mã 4, văn bản hết hiệu lực đều không vào tầng 1
    assert tier1_docs(metas, RELATIONS) == {"1", "2"}


def test_scan_chi_lay_dieu_co_dau_hieu_va_gan_the() -> None:
    rows = scan(CHUNKS, RELATIONS, {("1", "22"): ["the-22"]})
    assert [(r.doc_num, r.article, r.card_ids) for r in rows] == [
        ("45/2019/QH14", "22", "the-22"),
        ("10/2030/NĐ-CP", "3", ""),
    ]
    assert rows[1].signals == "65%; mức hưởng"


def test_merge_labels_giu_nhan_cu_va_do_phu() -> None:
    rows = scan(CHUNKS, RELATIONS, {("1", "22"): ["the-22"]})
    old = [{"doc_id": "1", "article": "22", "label": "A", "reason": "quy tắc tính"}]
    merged = merge_labels(rows, old)
    assert (merged[0].label, merged[0].reason) == ("A", "quy tắc tính")
    assert merged[1].label == ""
    merged[1] = merged[1].model_copy(update={"label": "A"})
    stats = coverage(merged)
    assert (stats["A"], stats["A_with_card"], stats["labelled"]) == (2, 1, 2)
    assert isinstance(merged[0], ScopeRow)


def test_special_subject_bat_ca_bo_quoc_phong_can_bo_nha_giao() -> None:
    from lawrag.agent.formula_scope import SPECIAL_SUBJECT

    for title in (
        "Thông tư hướng dẫn giải quyết hưởng các chế độ bảo hiểm xã hội trong Bộ Quốc phòng",
        "Nghị định quy định chế độ đối với cán bộ thôi việc, nghỉ hưu theo nguyện vọng",
        "Thông tư quy định chế độ trả tiền lương dạy thêm giờ đối với nhà giáo",
    ):
        assert SPECIAL_SUBJECT.search(title), title
    assert not SPECIAL_SUBJECT.search("Nghị định về hợp đồng trong đơn vị sự nghiệp công lập")


def test_carded_articles_lay_doc_id_tu_passage() -> None:
    from lawrag.agent.formula_cards import FormulaCard
    from lawrag.agent.formula_scope import carded_articles

    card = FormulaCard.model_validate(
        {
            "id": "nđ-8",
            "doc_id": "2",
            "doc_num": "10/2030/NĐ-CP",
            "article": "8",
            "title": "t",
            "asked": "a",
            "unit": "đồng",
            "facts": [{"name": "x", "description": "x"}],
            "cases": [
                {"passage_id": "1:46", "quotes": ["q"], "formula": "x"},
                {"passage_id": "2:8:3", "quotes": ["q"], "formula": "x"},
            ],
            "drafted_by": "test",
        }
    )
    # đoạn của luật (doc 1) được tính cho Điều của luật, không gán sang văn bản chứa thẻ
    assert carded_articles([card]) == {("1", "46"): ["nđ-8"], ("2", "8"): ["nđ-8"]}
