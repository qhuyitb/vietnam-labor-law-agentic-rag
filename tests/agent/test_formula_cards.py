"""Thẻ công thức (`agent/formula_cards.py`) và đường thẻ của bước bảng trường hợp (deviation #86).

Ví dụ là Điều 29 khoản 3 BLLĐ như `test_calc_table.py`, chủ đề không có trong bộ kiểm thử.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from tests.agent.fakes import ScriptedChat, make_retriever, settings
from tests.agent.test_calc_table import K3, P29, P29_K3, QUESTION, table
from tests.retrieval.fakes import make_chunk

from lawrag.agent.calc_table import check_table, drop_unstated_facts, run_calc_table
from lawrag.agent.deps import AgentDeps
from lawrag.agent.formula_cards import (
    CardCase,
    CardFact,
    FormulaCard,
    candidate_cards,
    card_table,
    describe_cards,
    load_cards_from,
    validate_card,
)
from lawrag.agent.llm import load_prompt
from lawrag.agent.state import CalcFact, CardFacts
from lawrag.tools.base import Passage

REPO = Path(__file__).resolve().parents[2]
CARDS_DIR = REPO / "data" / "formula_cards"


def card(**changes) -> FormulaCard:
    base = table()
    data = FormulaCard(
        id="bllđ-29-luong-cong-viec-moi",
        doc_id="139264",
        doc_num="45/2019/QH14",
        article="29",
        title="Tiền lương khi tạm thời chuyển làm công việc khác",
        asked=base.asked,
        unit=base.unit,
        facts=[
            CardFact(name="so_ngay", description="số ngày làm việc đã làm công việc mới"),
            CardFact(name="luong_cu", description="tiền lương của công việc cũ"),
            CardFact(name="luong_moi", description="tiền lương của công việc mới"),
            CardFact(name="luong_toi_thieu", description="mức lương tối thiểu"),
        ],
        cases=[
            CardCase(passage_id="139264:29:3", quotes=c.quotes, when=c.when, formula=c.formula)
            for c in base.cases
        ],
        drafted_by="test",
    )
    return data.model_copy(update=changes)


TEXTS = {"139264:29:3": K3}


def facts(**override: float) -> list[CalcFact]:
    found = [f for f in table().facts if f.name not in override]
    return found + [CalcFact(name=n, value=v, quote="") for n, v in override.items()]


# --- validate_card: phép kiểm offline ---


def test_the_dung_qua_moi_phep_kiem_offline() -> None:
    assert validate_card(card(), TEXTS) == []


def test_quote_phai_nam_nguyen_van_trong_doan() -> None:
    bad = card()
    bad.cases[0].quotes = ["được trả lương theo công việc cũ"]
    assert any("quote không nằm nguyên văn" in p for p in validate_card(bad, TEXTS))


def test_ten_chua_khai_bao_va_ty_le_khong_co_trong_quote() -> None:
    bad = card()
    bad.cases[2].formula = "max(luong_moi, 80% * luong_cu, phu_cap)"
    found = validate_card(bad, TEXTS)
    assert any("phu_cap chưa khai báo" in p for p in found)
    assert any("tỷ lệ 80%" in p for p in found)


def test_nguong_dieu_kien_phai_co_trong_quote() -> None:
    bad = card()
    bad.cases[1].when = "luong_moi < luong_cu and so_ngay <= 45"
    assert any("số 45" in p for p in validate_card(bad, TEXTS))


def test_doan_khong_co_trong_kho() -> None:
    bad = card()
    bad.cases[0].passage_id = "139264:30:1"
    assert any("không có đoạn 139264:30:1" in p for p in validate_card(bad, TEXTS))


def test_quote_tu_doan_phu_nhung_phai_co_quote_trong_doan_chinh() -> None:
    texts = {**TEXTS, "139264:30": "Điều phụ có mức 85% riêng."}
    extra = card()
    extra.cases[2].extra_passages = ["139264:30"]
    extra.cases[2].quotes = [*extra.cases[2].quotes, "Điều phụ có mức 85% riêng"]
    assert validate_card(extra, texts) == []
    extra.cases[2].quotes = ["Điều phụ có mức 85% riêng"]
    assert any("không quote nào nằm trong đoạn" in p for p in validate_card(extra, texts))


def test_doan_cap_dieu_ghep_tu_cac_khoan() -> None:
    whole = card()
    for c in whole.cases:
        c.passage_id = "139264:29"
    assert validate_card(whole, TEXTS) == []


# --- chọn thẻ ứng viên theo Điều trong ngữ cảnh ---


def test_the_ung_vien_theo_dieu_trong_ngu_canh() -> None:
    other = card(id="khac", doc_id="152668", article="55")
    for c in other.cases:
        c.passage_id = "152668:55:1"
    assert [c.id for c in candidate_cards([other, card()], [P29])] == [card().id]
    assert candidate_cards([other], [P29_K3]) == []


def test_mo_ta_the_cho_prompt() -> None:
    text = describe_cards([card()])
    assert "[card_id=bllđ-29-luong-cong-viec-moi]" in text
    assert "so_ngay (số)" in text and "3. khi luong_moi < luong_cu and so_ngay > 30" in text


# --- check_table với bảng dựng từ thẻ ---


def test_bang_cua_the_dat_va_tinh_dung() -> None:
    found, solution = check_table(card_table(card(), table().facts), QUESTION, [P29_K3], card())
    assert found == [] and solution is not None
    assert solution.chosen == 2 and solution.calculation.result_text == "8500000"
    assert solution.calculation.steps[0].startswith("Thẻ bllđ-29-luong-cong-viec-moi")


def test_so_ben_le_cua_cau_hoi_khong_bat_buoc_thanh_du_kien() -> None:
    question = QUESTION.replace("Hiện nay", "Công ty có 120 người lao động. Hiện nay")
    found, solution = check_table(card_table(card(), table().facts), question, [P29_K3], card())
    assert found == [] and solution is not None


def test_thieu_du_kien_khong_tinh() -> None:
    given = [f for f in table().facts if f.name != "luong_toi_thieu"]
    found, solution = check_table(card_table(card(), given), QUESTION, [P29_K3], card())
    assert solution is None
    assert any("thiếu dữ kiện luong_toi_thieu" in p for p in found)


def test_thieu_du_kien_cua_dieu_kien_khong_tinh() -> None:
    given = [f for f in table().facts if f.name != "so_ngay"]
    found, solution = check_table(card_table(card(), given), QUESTION, [P29_K3], card())
    assert solution is None and any("so_ngay" in p for p in found)


def test_du_kien_mac_dinh_cua_the() -> None:
    with_default = card()
    with_default.facts[3] = with_default.facts[3].model_copy(update={"default": 0.0})
    given = [f for f in table().facts if f.name != "luong_toi_thieu"]
    built = card_table(with_default, given)
    assert any(f.name == "luong_toi_thieu" and f.quote == "" for f in built.facts)
    found, solution = check_table(built, QUESTION, [P29_K3], with_default)
    assert found == [] and solution is not None and solution.calculation.result_text == "8500000"


def test_ten_la_va_quote_sai_bi_bat() -> None:
    given = [*table().facts, CalcFact(name="phu_cap", value=1, quote="40 ngày làm việc")]
    found, _ = check_table(card_table(card(), given), QUESTION, [P29_K3], card())
    assert any("phu_cap không có trong thẻ" in p for p in found)
    wrong = facts()
    wrong[0] = wrong[0].model_copy(update={"value": 41})
    found, _ = check_table(card_table(card(), wrong), QUESTION, [P29_K3], card())
    assert any("không khớp số trong quote" in p for p in found)


def test_doan_cua_truong_hop_duoc_chon_phai_co_trong_ngu_canh() -> None:
    unrelated = Passage.from_chunk(make_chunk("139264", "29", K3, clause="1"))
    found, solution = check_table(card_table(card(), table().facts), QUESTION, [unrelated], card())
    assert solution is None and any("chưa có trong ngữ cảnh" in p for p in found)


# --- run_calc_table: lượt thẻ trước, không đạt thì về bảng tự chép ---


def run_with_cards(replies, cards, question: str = QUESTION):
    llm = ScriptedChat(replies=replies)
    deps = AgentDeps(
        settings=settings(calc_table_enabled=True, formula_cards_enabled=True),
        retriever=make_retriever([]),
        llm=llm,
    )
    return run_calc_table(question, [P29_K3], "NGỮ CẢNH GIẢ", deps, cards), llm


def choice(card_id: str, given: list[CalcFact]) -> AIMessage:
    return AIMessage(content=CardFacts(card_id=card_id, facts=given).model_dump_json())


def test_luot_the_dat() -> None:
    result, llm = run_with_cards([choice(card().id, table().facts)], [card()])
    assert result.status == "verified" and result.source == "card"
    assert result.card_id == card().id and result.calculation.result_text == "8500000"
    assert len(llm.seen) == 1


def test_the_lam_lai_kem_loi_roi_dat() -> None:
    wrong = facts()
    wrong[0] = wrong[0].model_copy(update={"value": 41})
    result, llm = run_with_cards(
        [choice(card().id, wrong), choice(card().id, table().facts)], [card()]
    )
    assert result.status == "verified" and result.source == "card" and result.attempts == 2
    assert "không khớp số trong quote" in str(llm.seen[1])


def test_khong_the_nao_dung_thi_ve_bang_tu_chep() -> None:
    result, _ = run_with_cards(
        [choice("", []), AIMessage(content=table().model_dump_json())], [card()]
    )
    assert result.status == "verified" and result.source == "llm"
    assert result.card_problems == ["mô hình báo không thẻ nào đúng đại lượng câu hỏi"]


def test_the_khong_dat_thi_ve_bang_tu_chep_va_giu_loi() -> None:
    wrong = facts()
    wrong[0] = wrong[0].model_copy(update={"value": 41})
    result, _ = run_with_cards(
        [
            choice(card().id, wrong),
            choice(card().id, wrong),
            AIMessage(content=table().model_dump_json()),
        ],
        [card()],
    )
    assert result.source == "llm" and result.status == "verified"
    assert result.card_id == card().id and result.card_problems
    assert result.attempts == 3


def test_vi_du_trong_prompt_qua_duoc_phep_kiem_cua_the() -> None:
    system, _ = load_prompt("calc_facts")
    example = re.search(r"```json\n(.*?)\n```", system, re.DOTALL)
    question = re.search(r"CÂU HỎI VÍ DỤ: (.*)", system)
    assert example and question
    picked = CardFacts.model_validate_json(example.group(1))
    assert picked.card_id == card().id
    found, solution = check_table(
        card_table(card(), picked.facts), question.group(1), [P29], card()
    )
    assert found == [] and solution is not None
    assert solution.calculation.result_text == "10540000"


# --- thẻ trong repo ---


def repo_cards() -> list[FormulaCard]:
    return load_cards_from(CARDS_DIR.glob("*.yaml"))


def test_the_trong_repo_doc_duoc_va_khong_trung_id() -> None:
    cards = repo_cards()
    assert cards, "chưa có thẻ nào trong data/formula_cards"
    for c in cards:
        assert c.cases and c.facts and c.drafted_by
        assert all(f.kind == "flag" or f.description for f in c.facts)


CHUNKS = REPO / "data" / "processed" / "chunks.jsonl"


@pytest.mark.skipif(not CHUNKS.exists(), reason="cần data/processed/chunks.jsonl (make process)")
def test_the_trong_repo_qua_phep_kiem_offline_voi_kho() -> None:
    texts: dict[str, str] = {}
    with CHUNKS.open(encoding="utf-8") as fh:
        for line in fh:
            chunk = json.loads(line)
            texts[chunk["chunk_id"]] = chunk["text"]
    failed = {c.id: p for c in repo_cards() if (p := validate_card(c, texts))}
    assert failed == {}


# --- dữ kiện 0/1: phủ định, dữ kiện câu hỏi không nêu, mã thẻ lạ ---


def card_with(*extra: CardFact) -> FormulaCard:
    """Thẻ Điều 29 thêm dữ kiện không dùng trong công thức (như thâm niên, ngày lễ của thẻ khác)."""
    base = card()
    return base.model_copy(update={"facts": [*base.facts, *extra]})


def test_du_kien_so_bang_0_tu_cau_phu_dinh_duoc_chap_nhan() -> None:
    question = QUESTION.replace("Hiện nay", "Người lao động không có phụ cấp lương. Hiện nay")
    the = card_with(CardFact(name="phu_cap", description="phụ cấp lương hằng tháng"))
    given = [*table().facts, CalcFact(name="phu_cap", value=0, quote="không có phụ cấp lương")]
    found, solution = check_table(card_table(the, given), question, [P29_K3], the)
    assert found == [] and solution is not None
    # quote phủ định nhưng giá trị khác 0 vẫn bị bắt
    given[-1] = given[-1].model_copy(update={"value": 1})
    found, _ = check_table(card_table(the, given), question, [P29_K3], the)
    assert any("phu_cap" in p for p in found)


def test_du_kien_cau_hoi_khong_neu_bang_mac_dinh_thi_bo_quote_bia() -> None:
    the = card_with(CardFact(name="le_tet", description="làm vào ngày lễ", kind="flag", default=0))
    given = [*table().facts, CalcFact(name="le_tet", value=0, quote="không làm vào ngày lễ")]
    result, _ = run_with_cards([choice(the.id, given)], [the])
    assert result.status == "verified" and result.source == "card"


def test_du_kien_so_bang_0_quote_khong_khop_coi_nhu_cau_hoi_khong_neu() -> None:
    the = card_with(CardFact(name="so_nam_dong", description="số năm đã đóng bảo hiểm xã hội"))
    given = [*table().facts, CalcFact(name="so_nam_dong", value=0, quote="40 ngày làm việc")]
    result, _ = run_with_cards([choice(the.id, given)], [the])
    assert result.status == "verified" and result.source == "card"
    # công thức cần dữ kiện đó thì vẫn không tính, báo thiếu dữ kiện thay vì tính với 0
    given = [f for f in table().facts if f.name != "luong_toi_thieu"]
    given.append(CalcFact(name="luong_toi_thieu", value=0, quote="40 ngày làm việc"))
    kept = drop_unstated_facts(card(), given, QUESTION)
    found, solution = check_table(card_table(card(), kept), QUESTION, [P29_K3], card())
    assert solution is None and any("thiếu dữ kiện luong_toi_thieu" in p for p in found)


def test_ma_the_la_thi_nhac_danh_sach_ma_hop_le() -> None:
    result, llm = run_with_cards(
        [choice("bllđ-99-ngung-viec", table().facts), choice(card().id, table().facts)], [card()]
    )
    assert result.status == "verified" and result.source == "card" and result.attempts == 2
    assert f"mã hợp lệ: {card().id}" in str(llm.seen[1])
