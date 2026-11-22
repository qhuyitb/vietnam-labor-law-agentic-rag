"""Cấu hình Prometheus + Grafana của profile `monitoring` (deviation #24), kiểm offline.

Dashboard chỉ được dùng metric thật sự có: của API (instrumentator + `api/metrics.py`) và của vLLM
bản V1 (docs vLLM "Production Metrics"; counter lộ ra kèm đuôi `_total`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MONITORING = ROOT / "docker" / "monitoring"

KNOWN_METRICS = {
    # prometheus-fastapi-instrumentator
    "http_requests_total",
    "http_request_duration_seconds_bucket",
    # lawrag.api.metrics
    "lawrag_questions_total",
    "lawrag_question_seconds_bucket",
    # vLLM V1
    "vllm:num_requests_running",
    "vllm:num_requests_waiting",
    "vllm:time_to_first_token_seconds_bucket",
    "vllm:generation_tokens_total",
    "vllm:prompt_tokens_total",
    "vllm:prefix_cache_hits_total",
    "vllm:prefix_cache_queries_total",
    "vllm:kv_cache_usage_perc",
}
PROMQL_FUNCS = {"histogram_quantile", "sum", "rate", "max"}


def _dashboard() -> dict:
    path = MONITORING / "grafana" / "provisioning" / "dashboards" / "lawrag-load.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_prometheus_scrape_api_va_vllm_tu_file_sd() -> None:
    config = yaml.safe_load((MONITORING / "prometheus.yml").read_text(encoding="utf-8"))
    jobs = {job["job_name"]: job for job in config["scrape_configs"]}
    assert jobs["api"]["static_configs"][0]["targets"] == ["api:8090"]
    assert jobs["vllm"]["file_sd_configs"][0]["files"] == ["/etc/prometheus/targets/vllm.json"]


def test_dashboard_chi_dung_metric_da_biet_va_datasource_da_provision() -> None:
    datasource = yaml.safe_load(
        (MONITORING / "grafana" / "provisioning" / "datasources" / "prometheus.yml").read_text(
            encoding="utf-8"
        )
    )
    uid = datasource["datasources"][0]["uid"]
    panels = [p for p in _dashboard()["panels"] if p["type"] != "row"]
    assert panels
    for panel in panels:
        assert panel["datasource"]["uid"] == uid
        for target in panel["targets"]:
            expr = re.sub(r"\{[^}]*\}|\[[^\]]*\]|by \([^)]*\)", "", target["expr"])
            names = set(re.findall(r"[a-z_:][a-z0-9_:]*", expr)) - PROMQL_FUNCS
            assert names <= KNOWN_METRICS, (panel["title"], names - KNOWN_METRICS)


def test_dashboard_id_panel_khong_trung() -> None:
    ids = [p["id"] for p in _dashboard()["panels"]]
    assert len(ids) == len(set(ids))
