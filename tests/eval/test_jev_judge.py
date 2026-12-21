"""Test client Jev và cách tính chỉ số kiểu RAGAS (HTTP giả, không gọi mạng)."""

from __future__ import annotations

import pytest
import requests

from lawrag.config import Settings
from lawrag.eval.jev_judge import (
    INSTRUCTIONS,
    JevScores,
    build_request,
    count_uncertain,
    judge_item,
    metrics_from_probs,
)
from lawrag.eval.judge_items import JudgeItem

ANSWER = "Người lao động được nghỉ hằng năm 12 ngày. Mức lương làm thêm giờ ít nhất bằng 150%."
REFERENCE = "Người lao động được nghỉ 12 ngày mỗi năm. Làm thêm ngày thường trả ít nhất 150%."
KEYS = ["p_45-2019-qh14_d113_k1", "p_45-2019-qh14_d98_k1"]


def make_item(*, passages: bool = True) -> JudgeItem:
    return JudgeItem(
        id="q1-01",
        group=1,
        split="dev",
        question="Người lao động được nghỉ hằng năm bao nhiêu ngày?",
        answer=ANSWER,
        reference_answer=REFERENCE,
        passages=["[Điều 113 khoản 1] Bộ luật\nNghỉ 12 ngày.", "[Điều 98 khoản 1] Bộ luật\n150%."]
        if passages
        else [],
        passage_ids=["d:113:1", "d:98:1"] if passages else [],
        passage_keys=KEYS if passages else [],
        context_source="chunks" if passages else "none",
        context_truncated=False,
        log_mismatch=0,
    )


class FakeResponse:
    def __init__(self, status: int, payload: dict | None = None, headers: dict | None = None):
        self.status_code = status
        self._payload = payload
        self.headers = headers or {}
        self.text = "" if payload is None else str(payload)

    def json(self) -> dict:
        if self._payload is None:
            raise ValueError("không phải JSON")
        return self._payload


class FakeSession:
    """Ghi lại request; mỗi lần post trả phản hồi kế tiếp, hoặc gọi hàm dựng phản hồi từ body."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def post(self, url, *, json, headers, timeout):
        self.calls.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        nxt = self.responses.pop(0)
        return nxt(json) if callable(nxt) else nxt


def answer_all(noul: float = 0.9, supported: float = 0.8, contradicted: float = 0.1):
    """Phản hồi 200 trả lời mọi câu hỏi trong body với xác suất cho sẵn."""

    def build(body: dict) -> FakeResponse:
        answers = {}
        for qid, q in body["questions"].items():
            if q["type"] == "noul":
                answers[qid] = {"noul": noul}
            elif q["type"] == "choice":
                rest = 1 - supported - contradicted
                probs = {
                    "supported": supported,
                    "contradicted": contradicted,
                    "not_addressed": rest,
                }
                answers[qid] = {
                    "choice": "supported",
                    "confidence": supported,
                    "probabilities": probs,
                }
            else:
                answers[qid] = {
                    "score": 3,
                    "probabilities": {"0": 0.0, "1": 0.0, "2": 0.2, "3": 0.8, "4": 0.0},
                    "confidence": 0.8,
                }
        payload = {"model": "jev-1.14.0", "answers": answers, "usage": {"input_tokens": 100}}
        return FakeResponse(200, payload)

    return build


@pytest.fixture
def jev_settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"judge_backend": "jev", "typesafe_api_key": "sk-test"})


def test_request_shape_and_pinned_model(jev_settings):
    session = FakeSession([answer_all()])
    judge_item(make_item(), jev_settings, session=session)
    call = session.calls[0]
    assert call["json"]["model"] == "jev-1.14.0"
    assert call["headers"]["Authorization"] == "Bearer sk-test"
    assert call["url"] == "https://api.typesafe.ai/v1/systemone"
    assert call["timeout"] == jev_settings.jev_timeout_s
    assert set(call["json"]) == {"model", "state", "questions"}


def test_one_question_per_answer_sentence_reference_sentence_and_passage():
    body, plan = build_request(make_item(), model="jev-1.14.0", lang="en", nonce="n")
    assert plan == {
        "faith": ["faith_00", "faith_01"],
        "recall": ["recall_00", "recall_01"],
        "prec": [f"prec_{k}" for k in KEYS],
        "ac_prec": ["ac_prec_00", "ac_prec_01"],
        "ac_rec": ["ac_rec_00", "ac_rec_01"],
    }
    qs = body["questions"]
    assert qs["faith_00"]["type"] == "choice"
    assert "«Người lao động được nghỉ hằng năm 12 ngày.»" in qs["faith_00"]["instructions"]
    assert "«Người lao động được nghỉ 12 ngày mỗi năm.»" in qs["recall_00"]["instructions"]
    assert "«Mức lương làm thêm giờ ít nhất bằng 150%.»" in qs["ac_prec_01"]["instructions"]
    assert "«Làm thêm ngày thường trả ít nhất 150%.»" in qs["ac_rec_01"]["instructions"]
    for qid in ["recall_00", "prec_" + KEYS[0], "ac_prec_00", "ac_rec_00", "ac_conclusion"]:
        assert qs[qid]["type"] == "noul"
        assert set(qs[qid]["criteria"]) == {"true", "false"}
    assert qs["ac_no_contradiction"]["type"] == "noul"
    assert qs["relevancy"]["instructions"] == "`answer` directly addresses `question`."
    score = qs["correctness_level"]
    assert score["type"] == "score"
    assert len(score["criteria"]) == 5
    assert score["criteria"][0].startswith("The answer contradicts")
    assert score["criteria"][4].startswith("Same legal conclusion")


def test_no_context_has_only_correctness_and_relevancy():
    body, plan = build_request(make_item(passages=False), model="m", lang="en", nonce="n")
    assert plan["faith"] == plan["recall"] == plan["prec"] == []
    assert not any(q.startswith(("faith_", "recall_", "prec_")) for q in body["questions"])
    assert {"ac_conclusion", "ac_no_contradiction", "correctness_level", "relevancy"} <= set(
        body["questions"]
    )
    assert body["state"]["passages"] == {}


def test_state_passages_use_headings_and_nonce_changes_per_repeat(jev_settings):
    session = FakeSession([answer_all(), answer_all()])
    judge_item(make_item(), jev_settings, session=session, repeats=2)
    states = [c["json"]["state"] for c in session.calls]
    assert set(states[0]) == {"question", "answer", "reference_answer", "passages", "nonce"}
    assert states[0]["passages"][KEYS[0]].split("\n")[0] == "[Điều 113 khoản 1] Bộ luật"
    assert states[0]["nonce"] != states[1]["nonce"]
    assert states[0]["nonce"] and states[1]["nonce"]


def test_passages_are_a_dict_with_stable_keys_and_precision_questions_name_them():
    body, _ = build_request(make_item(), model="m", lang="en", nonce="n")
    assert list(body["state"]["passages"]) == KEYS
    for key in KEYS:
        assert f"`passages.{key}`" in body["questions"][f"prec_{key}"]["instructions"]


def test_faithfulness_choice_options_are_named_not_lettered():
    for lang in ("en", "vi"):
        body, _ = build_request(make_item(), model="m", lang=lang, nonce="n")
        criteria = body["questions"]["faith_00"]["criteria"]
        assert list(criteria) == ["supported", "contradicted", "not_addressed"]
        assert all(criteria.values())
    assert set(INSTRUCTIONS["en"]) == set(INSTRUCTIONS["vi"])


def test_vietnamese_instructions_are_used_for_vi():
    body, _ = build_request(make_item(), model="m", lang="vi", nonce="n")
    assert body["questions"]["relevancy"]["instructions"] == INSTRUCTIONS["vi"]["relevancy"]
    assert body["questions"]["relevancy"]["instructions"] != INSTRUCTIONS["en"]["relevancy"]


PLAN = {
    "faith": ["faith_00", "faith_01", "faith_02"],
    "recall": [],
    "prec": [],
    "ac_prec": [],
    "ac_rec": [],
}


def faith_probs(supported: list[float], contradicted: list[float]) -> dict[str, float]:
    probs = {}
    for i, (s, c) in enumerate(zip(supported, contradicted, strict=True)):
        probs[f"faith_{i:02d}:supported"] = s
        probs[f"faith_{i:02d}:contradicted"] = c
        probs[f"faith_{i:02d}:not_addressed"] = 1 - s - c
    return probs


def test_metrics_from_probs_faithfulness_and_contradiction():
    probs = faith_probs([0.9, 0.4, 0.6], [0.05, 0.55, 0.1])
    m = metrics_from_probs(PLAN, probs, None)
    assert m["faithfulness"] == pytest.approx(2 / 3)
    assert m["contradiction_rate"] == pytest.approx(1 / 3)
    # Không có đơn vị nào: None, không phải 0
    assert m["context_recall"] is None
    assert m["context_precision"] is None
    assert m["answer_correctness"] is None
    assert m["answer_relevancy"] is None
    assert m["correctness_level"] is None


def test_missing_unit_is_left_out_not_zero():
    probs = faith_probs([0.9, 0.4, 0.6], [0.05, 0.55, 0.1])
    for opt in ("supported", "contradicted", "not_addressed"):
        del probs[f"faith_01:{opt}"]
    m = metrics_from_probs(PLAN, probs, None)
    assert m["faithfulness"] == 1.0
    assert m["contradiction_rate"] == 0.0
    assert metrics_from_probs(PLAN, {}, None)["faithfulness"] is None


def test_context_precision_average_precision():
    plan = {**PLAN, "faith": [], "prec": ["prec_a", "prec_b", "prec_c"]}
    m = metrics_from_probs(plan, {"prec_a": 0.9, "prec_b": 0.1, "prec_c": 0.7}, None)
    assert m["context_precision"] == pytest.approx((1 / 1 + 2 / 3) / 2)
    none_relevant = metrics_from_probs(plan, {"prec_a": 0.1, "prec_b": 0.2, "prec_c": 0.3}, None)
    assert none_relevant["context_precision"] == 0.0


def test_context_recall_share_of_reference_sentences():
    plan = {**PLAN, "faith": [], "recall": ["recall_00", "recall_01"]}
    assert metrics_from_probs(plan, {"recall_00": 0.8, "recall_01": 0.2}, None)[
        "context_recall"
    ] == pytest.approx(0.5)


def test_answer_correctness_f1():
    plan = {
        **PLAN,
        "faith": [],
        "ac_prec": ["ac_prec_00", "ac_prec_01", "ac_prec_02"],
        "ac_rec": ["ac_rec_00", "ac_rec_01"],
    }
    probs = {
        "ac_prec_00": 0.9,
        "ac_prec_01": 0.8,
        "ac_prec_02": 0.1,
        "ac_rec_00": 0.95,
        "ac_rec_01": 0.2,
        "ac_conclusion": 0.85,
        "ac_no_contradiction": 0.7,
        "relevancy": 0.99,
    }
    m = metrics_from_probs(plan, probs, None)
    assert m["answer_correctness"] == pytest.approx(2 * (2 / 3) * 0.5 / (2 / 3 + 0.5))
    assert m["answer_correctness"] == pytest.approx(0.5714, abs=1e-4)
    assert m["ac_conclusion"] == 0.85
    assert m["ac_no_contradiction"] == 0.7
    assert m["answer_relevancy"] == 0.99
    zero = {k: 0.1 for k in probs}
    assert metrics_from_probs(plan, zero, None)["answer_correctness"] == 0.0


def test_correctness_level_is_argmax_and_expected_is_reported():
    m = metrics_from_probs(PLAN, {}, {"2": 0.45, "3": 0.55})
    assert m["correctness_level"] == 3
    assert m["correctness_expected"] == pytest.approx(0.6375)


def test_uncertain_units_counted():
    probs = {"recall_00": 0.2, "recall_01": 0.5, "prec_a": 0.69, "relevancy": 0.71}
    assert count_uncertain(probs) == 2
    # Với Choice chỉ đếm P(supported)
    choice = {
        "faith_00:supported": 0.5,
        "faith_00:contradicted": 0.4,
        "faith_00:not_addressed": 0.1,
    }
    assert count_uncertain(choice) == 1


def test_repeats_are_averaged_and_instability_reported(jev_settings):
    session = FakeSession([answer_all(noul=0.8), answer_all(noul=0.6)])
    # Không có ngữ cảnh: chỉ có câu Noul, mọi xác suất đổi đúng 0,2 giữa hai lần
    scores = judge_item(make_item(passages=False), jev_settings, session=session, repeats=2)
    assert scores.repeats == 2
    assert scores.unit_probs["relevancy"] == pytest.approx(0.7)
    assert scores.answer_relevancy == pytest.approx(0.7)
    assert scores.instability == pytest.approx(0.2)
    assert scores.input_tokens == 200

    # Có ngữ cảnh: 11 khóa Noul đổi 0,2, 6 khóa Choice giữ nguyên
    mixed = judge_item(
        make_item(),
        jev_settings,
        session=FakeSession([answer_all(noul=0.8), answer_all(noul=0.6)]),
        repeats=2,
    )
    assert len(mixed.unit_probs) == 17
    assert mixed.instability == pytest.approx(0.2 * 11 / 17)
    assert scores.model == "jev-1.14.0"
    assert scores.correctness_level == 3
    assert scores.error is None
    single = judge_item(make_item(), jev_settings, session=FakeSession([answer_all()]))
    assert single.instability is None
    assert single.repeats == 1


def test_judge_item_end_to_end_metrics(jev_settings):
    scores = judge_item(make_item(), jev_settings, session=FakeSession([answer_all()]))
    assert isinstance(scores, JevScores)
    assert scores.faithfulness == 1.0
    assert scores.contradiction_rate == 0.0
    assert scores.context_recall == 1.0
    assert scores.context_precision == 1.0
    assert scores.answer_correctness == 1.0
    assert scores.correctness_expected == pytest.approx((2 * 0.2 + 3 * 0.8) / 4)
    assert scores.uncertain_units == 0
    assert scores.unit_probs["faith_00:supported"] == 0.8


def test_missing_answer_in_response_is_a_per_unit_miss(jev_settings):
    def partial(body):
        resp = answer_all()(body)
        del resp._payload["answers"]["relevancy"]
        del resp._payload["answers"]["faith_01"]
        return resp

    scores = judge_item(make_item(), jev_settings, session=FakeSession([partial]))
    assert scores.answer_relevancy is None
    assert "relevancy" not in scores.unit_probs
    assert "faith_01:supported" not in scores.unit_probs
    assert scores.faithfulness == 1.0
    assert scores.error is None


def test_one_failed_repeat_keeps_others_and_all_failed_is_error(jev_settings):
    session = FakeSession([FakeResponse(400, {"error": "bad"}), answer_all(noul=0.6)])
    scores = judge_item(make_item(), jev_settings, session=session, repeats=2)
    assert scores.error is None
    assert scores.repeats == 1
    assert scores.answer_relevancy == pytest.approx(0.6)
    assert scores.instability is None

    failed = judge_item(
        make_item(),
        jev_settings,
        session=FakeSession([FakeResponse(400, {"error": "bad"}), FakeResponse(401, None)]),
        repeats=2,
    )
    assert failed.error and "401" in failed.error
    assert failed.repeats == 0
    assert failed.answer_relevancy is None
    assert failed.faithfulness is None
    assert failed.unit_probs == {}


def test_429_retries_then_error_never_zero(jev_settings):
    sleeps: list[float] = []
    session = FakeSession([FakeResponse(429, None, {"Retry-After": "7"}) for _ in range(4)])
    scores = judge_item(make_item(), jev_settings, session=session, sleep=sleeps.append)
    assert len(session.calls) == 4  # 1 lần đầu + 3 lần retry
    assert sleeps == [7.0, 7.0, 7.0]
    assert scores.error and "429" in scores.error
    assert scores.faithfulness is None
    assert scores.answer_correctness is None


def test_5xx_then_success_is_retried(jev_settings):
    sleeps: list[float] = []
    session = FakeSession([FakeResponse(529, None), FakeResponse(503, None), answer_all()])
    scores = judge_item(make_item(), jev_settings, session=session, sleep=sleeps.append)
    assert len(session.calls) == 3
    assert len(sleeps) == 2
    assert scores.error is None
    assert scores.faithfulness == 1.0
    # Retry gửi lại đúng body (cùng nonce)
    assert session.calls[0]["json"] == session.calls[2]["json"]


def test_missing_key_raises_before_request(settings):
    session = FakeSession([])
    with pytest.raises(ValueError, match="thiếu TYPESAFE_API_KEY"):
        judge_item(
            make_item(),
            settings.model_copy(update={"judge_backend": "jev", "typesafe_api_key": ""}),
            session=session,
        )
    assert session.calls == []


def test_malformed_answers_are_reported_and_other_units_kept(jev_settings):
    def malformed(body):
        resp = answer_all()(body)
        answers = resp._payload["answers"]
        answers["faith_00"] = {"choice": "supported", "confidence": 0.8}  # thiếu probabilities
        answers["relevancy"] = {"noul": "cao"}
        answers["ac_conclusion"] = {"noul": 1.5}
        answers["correctness_level"] = {"probabilities": {"²": 0.5, "x": "y"}}
        answers["ac_rec_00"] = "không phải dict"
        return resp

    scores = judge_item(make_item(), jev_settings, session=FakeSession([malformed]))
    assert scores.error == (
        "unparsed: faith_00, ac_rec_00, ac_conclusion, correctness_level, relevancy"
    )
    assert scores.answer_relevancy is None
    assert scores.ac_conclusion is None
    assert scores.correctness_level is None
    assert "faith_00:supported" not in scores.unit_probs
    assert scores.faithfulness == 1.0  # từ faith_01 còn lại
    assert scores.repeats == 1


def test_garbled_usage_and_model_do_not_raise(jev_settings):
    def garbled(body):
        resp = answer_all()(body)
        resp._payload["usage"] = "nhiều"
        resp._payload["model"] = 123
        return resp

    def bad_tokens(body):
        resp = answer_all()(body)
        resp._payload["usage"] = {"input_tokens": "x"}
        return resp

    scores = judge_item(
        make_item(), jev_settings, session=FakeSession([garbled, bad_tokens]), repeats=2
    )
    assert scores.error is None
    assert scores.repeats == 2
    assert scores.input_tokens == 0
    assert scores.model == "jev-1.14.0"  # model 123 của lần đầu bị bỏ, lấy của lần sau


@pytest.mark.parametrize("payload", [[1, 2], {"answers": [1]}, {"model": "jev-1.14.0"}])
def test_garbled_body_is_a_failed_repeat(jev_settings, payload):
    scores = judge_item(
        make_item(), jev_settings, session=FakeSession([FakeResponse(200, payload)])
    )
    assert scores.error
    assert scores.repeats == 0
    assert scores.faithfulness is None


@pytest.mark.parametrize(
    ("header", "expected"),
    [("-5", [0.0] * 3), ("inf", [60.0] * 3), ("1e9", [60.0] * 3), ("30", [30.0] * 3)],
)
def test_retry_after_is_clamped(jev_settings, header, expected):
    sleeps: list[float] = []
    session = FakeSession([FakeResponse(429, None, {"Retry-After": header}) for _ in range(4)])
    scores = judge_item(make_item(), jev_settings, session=session, sleep=sleeps.append)
    assert sleeps == expected
    assert scores.error


@pytest.mark.parametrize("header", ["Wed, 21 Nov 2026 07:28:00 GMT", "nan", ""])
def test_non_numeric_retry_after_falls_back_to_backoff(jev_settings, header):
    sleeps: list[float] = []
    session = FakeSession([FakeResponse(503, None, {"Retry-After": header}) for _ in range(4)])
    judge_item(make_item(), jev_settings, session=session, sleep=sleeps.append)
    assert sleeps == [1.0, 2.0, 4.0]


class RaisingSession(FakeSession):
    """Phần tử là exception thì ném ra thay vì trả phản hồi."""

    def post(self, url, *, json, headers, timeout):
        self.calls.append({"url": url, "json": json})
        nxt = self.responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt(json) if callable(nxt) else nxt


def test_connection_error_and_timeout_are_retried(jev_settings):
    sleeps: list[float] = []
    session = RaisingSession(
        [requests.ConnectionError("mất kết nối"), requests.Timeout("quá giờ"), answer_all()]
    )
    scores = judge_item(make_item(), jev_settings, session=session, sleep=sleeps.append)
    assert len(session.calls) == 3
    assert sleeps == [1.0, 2.0]
    assert scores.error is None
    assert scores.faithfulness == 1.0


def test_any_request_exception_ends_as_error_not_crash(jev_settings):
    session = RaisingSession([requests.exceptions.ChunkedEncodingError("đứt") for _ in range(4)])
    scores = judge_item(make_item(), jev_settings, session=session, sleep=lambda _: None)
    assert len(session.calls) == 4
    assert scores.error and "ChunkedEncodingError" in scores.error
    assert scores.repeats == 0


def test_repeats_below_one_raise(jev_settings):
    session = FakeSession([])
    with pytest.raises(ValueError):
        judge_item(make_item(), jev_settings, session=session, repeats=0)
    assert session.calls == []
