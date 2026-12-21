"""Test backend Qwen3-32B của judge: schema, body request, đọc phán quyết, lỗi, lặp (HTTP giả)."""

from __future__ import annotations

import json

import pytest
from tests.eval.test_jev_judge import FakeResponse, FakeSession, make_item

from lawrag.config import Settings
from lawrag.eval.jev_judge import build_request, judge_item
from lawrag.eval.qwen_judge import chat_body, to_jev_answers, verdict_schema


@pytest.fixture
def qwen_settings(settings: Settings) -> Settings:
    return settings.model_copy(
        update={
            "judge_backend": "qwen",
            "judge_base_url": "http://judge:8001/v1/",
            "judge_api_key": "judge-key",
        }
    )


def _questions() -> dict:
    body, _ = build_request(make_item(), model="m", lang="en", nonce="n")
    return body["questions"]


def verdicts(noul: bool = True, faith: str = "supported", level: int = 3) -> dict:
    out = {}
    for qid, q in _questions().items():
        out[qid] = {"noul": noul, "choice": faith, "score": level}[q["type"]]
    return out


def chat(content, finish: str = "stop") -> FakeResponse:
    text = content if isinstance(content, str) else json.dumps(content)
    return FakeResponse(
        200,
        {
            "model": "Qwen/Qwen3-32B-AWQ",
            "choices": [{"message": {"content": text}, "finish_reason": finish}],
            "usage": {"prompt_tokens": 5000},
        },
    )


def test_schema_mot_truong_bat_buoc_moi_id_theo_kieu():
    qs = _questions()
    schema = verdict_schema(qs)
    assert schema["required"] == list(qs)
    assert schema["additionalProperties"] is False
    props = schema["properties"]
    assert props["faith_00"] == {
        "type": "string",
        "enum": ["supported", "contradicted", "not_addressed"],
    }
    assert props["recall_00"] == {"type": "boolean"}
    assert props["correctness_level"] == {"type": "integer", "enum": [0, 1, 2, 3, 4]}


def test_body_tat_thinking_ep_json_va_bo_nonce(qwen_settings):
    body, _ = build_request(make_item(), model="m", lang="vi", nonce="abc123")
    req = chat_body(body, qwen_settings, lang="vi", seed=7)
    assert req["model"] == "Qwen/Qwen3-32B-AWQ"
    assert req["chat_template_kwargs"] == {"enable_thinking": False}
    assert req["temperature"] == 0.0 and req["seed"] == 7
    assert req["response_format"]["type"] == "json_schema"
    assert req["response_format"]["json_schema"]["schema"] == verdict_schema(body["questions"])
    user = json.loads(req["messages"][1]["content"])
    assert "nonce" not in user["state"] and user["questions"] == body["questions"]
    assert req["messages"][0]["content"].startswith("Bạn chấm")


def test_phan_quyet_cung_thanh_xac_suat_mot_khong():
    qs = _questions()
    ans = to_jev_answers(verdicts(noul=False, faith="contradicted", level=4), qs)
    assert ans["recall_00"] == {"noul": 0.0}
    assert ans["faith_00"]["probabilities"] == {
        "supported": 0.0,
        "contradicted": 1.0,
        "not_addressed": 0.0,
    }
    assert ans["correctness_level"]["probabilities"]["4"] == 1.0


def test_judge_item_qua_vllm_ra_chi_so(qwen_settings):
    session = FakeSession([chat(verdicts())])
    scores = judge_item(make_item(), qwen_settings, session=session)
    call = session.calls[0]
    assert call["url"] == "http://judge:8001/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer judge-key"
    assert call["timeout"] == qwen_settings.judge_timeout_s
    assert scores.error is None and scores.repeats == 1
    assert scores.faithfulness == 1.0 and scores.contradiction_rate == 0.0
    assert scores.answer_correctness == 1.0 and scores.answer_relevancy == 1.0
    assert scores.correctness_level == 3 and scores.correctness_expected == 0.75
    assert scores.uncertain_units == 0
    assert scores.model == "Qwen/Qwen3-32B-AWQ" and scores.input_tokens == 5000


def test_khong_can_typesafe_key(qwen_settings):
    settings = qwen_settings.model_copy(update={"typesafe_api_key": ""})
    assert judge_item(make_item(), settings, session=FakeSession([chat(verdicts())])).repeats == 1


@pytest.mark.parametrize(
    ("response", "needle"),
    [
        (chat("{không phải json"), "không phải JSON"),
        (chat("[1, 2]"), "không phải object JSON"),
        (chat(verdicts(), finish="length"), "JUDGE_MAX_TOKENS"),
        (FakeResponse(200, {"choices": []}), "choices"),
    ],
)
def test_dau_ra_hong_ghi_loi_khong_dung(qwen_settings, response, needle):
    scores = judge_item(make_item(), qwen_settings, session=FakeSession([response]))
    assert scores.repeats == 0 and scores.faithfulness is None
    assert needle in scores.error


def test_truong_sai_kieu_vao_unparsed(qwen_settings):
    bad = verdicts() | {"faith_00": "maybe", "recall_01": "yes"}
    scores = judge_item(make_item(), qwen_settings, session=FakeSession([chat(bad)]))
    assert scores.error == "unparsed: faith_00, recall_01"
    assert scores.faithfulness == 1.0  # tính từ faith_01


def test_lap_lai_doi_seed_va_lay_trung_binh(qwen_settings):
    session = FakeSession([chat(verdicts(noul=True)), chat(verdicts(noul=False))])
    scores = judge_item(make_item(), qwen_settings, session=session, repeats=2)
    assert [c["json"]["seed"] for c in session.calls] == [42, 43]
    assert scores.repeats == 2
    assert scores.unit_probs["relevancy"] == 0.5
    assert scores.answer_relevancy == 0.5
    assert scores.instability is not None and scores.instability > 0
