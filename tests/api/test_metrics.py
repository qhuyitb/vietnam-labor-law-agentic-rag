"""`GET /metrics` cho Prometheus và hai metric riêng theo câu hỏi.

Registry của prometheus_client là toàn cục, dùng chung giữa các test: chỉ so chênh lệch trước/sau.
"""

from __future__ import annotations

from prometheus_client import REGISTRY
from tests.agent.test_agent_graph import MIN_WAGE, happy
from tests.api.helpers import make_client
from tests.api.test_chat import _down_graph


def _value(name: str, **labels: str) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def test_metrics_mo_o_api_va_khong_vao_openapi() -> None:
    client, _ = make_client(happy())
    client.post("/invoke", json={"question": MIN_WAGE})
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "http_request_duration_seconds" in r.text
    assert 'handler="/invoke"' in r.text
    assert "lawrag_questions_total" in r.text
    assert "/metrics" not in client.get("/openapi.json").json()["paths"]


def test_cau_tra_loi_xong_tang_dem_theo_outcome_va_ghi_do_tre() -> None:
    answered = _value("lawrag_questions_total", kind="question", outcome="answered")
    timed = _value("lawrag_question_seconds_count", kind="question")
    client, _ = make_client(happy())
    assert client.post("/invoke", json={"question": MIN_WAGE}).status_code == 200
    assert _value("lawrag_questions_total", kind="question", outcome="answered") == answered + 1
    assert _value("lawrag_question_seconds_count", kind="question") == timed + 1


def test_luot_loi_chi_dem_error_khong_ghi_do_tre() -> None:
    errors = _value("lawrag_questions_total", kind="question", outcome="error")
    timed = _value("lawrag_question_seconds_count", kind="question")
    client, _ = make_client(graph_factory=_down_graph)
    assert client.post("/invoke", json={"question": MIN_WAGE}).status_code == 503
    assert _value("lawrag_questions_total", kind="question", outcome="error") == errors + 1
    assert _value("lawrag_question_seconds_count", kind="question") == timed


def test_hai_app_trong_mot_tien_trinh_khong_loi_dang_ky_trung() -> None:
    first, _ = make_client(happy())
    second, _ = make_client(happy())
    assert first.get("/metrics").status_code == 200
    assert second.get("/metrics").status_code == 200
