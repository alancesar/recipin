"""OpenTelemetry setup, OTLP/HTTP export, trace-correlated logs and metrics."""

from __future__ import annotations

import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opentelemetry import metrics, trace
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import InMemoryLogRecordExporter, SimpleLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from recipes import telemetry
from recipes.app import create_app

from conftest import TEST_DATABASE_URL, URL


@pytest.mark.parametrize(
    ("env", "expected_endpoint", "expected_auth"),
    [
        ({}, None, None),
        ({telemetry.ENV_ENDPOINT: "https://otel.example.org"}, None, None),
        ({telemetry.ENV_USER: "u", telemetry.ENV_PASSWORD: "p"}, None, None),
        (
            {
                telemetry.ENV_ENDPOINT: "https://otel.example.org/",
                telemetry.ENV_USER: "u",
                telemetry.ENV_PASSWORD: "p",
            },
            "https://otel.example.org",
            "Basic dTpw",
        ),
        (
            {
                telemetry.ENV_ENDPOINT: "https://otel.example.org",
                telemetry.ENV_HEADERS: "Authorization=Bearer x==, X-Scope=a=b",
                telemetry.ENV_USER: "u",
                telemetry.ENV_PASSWORD: "p",
            },
            "https://otel.example.org",
            "Bearer x==",
        ),
        (
            {
                telemetry.ENV_ENDPOINT: "https://otel.example.org",
                telemetry.ENV_HEADERS: "authorization=Basic custom==",
                telemetry.ENV_USER: "u",
                telemetry.ENV_PASSWORD: "p",
            },
            "https://otel.example.org",
            "Basic custom==",
        ),
    ],
)
def test_config_from_env(
    env: dict[str, str],
    expected_endpoint: str | None,
    expected_auth: str | None,
) -> None:
    cfg = telemetry.config_from_env(env)
    if expected_endpoint is None:
        assert cfg is None
        return
    assert cfg is not None
    assert cfg.endpoint == expected_endpoint
    auth_values = [v for k, v in cfg.headers.items() if k.lower() == "authorization"]
    assert auth_values == [expected_auth]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", 1.0),
        ("0.25", 0.25),
        ("0", 0.0),
        ("1", 1.0),
        ("2", 1.0),
        ("-0.5", 1.0),
        ("abc", 1.0),
        ("nan", 1.0),
        ("inf", 1.0),
    ],
)
def test_sampler_ratio(raw: str, expected: float) -> None:
    assert telemetry.sampler_ratio({telemetry.ENV_TRACES_SAMPLER_ARG: raw}) == expected


def test_service_name() -> None:
    assert telemetry.service_name(env={}) == "recipin"
    assert telemetry.service_name(env={telemetry.ENV_SERVICE_NAME: "  "}) == "recipin"
    assert telemetry.service_name(env={telemetry.ENV_SERVICE_NAME: "recipin-prod"}) == "recipin-prod"


def test_setup_disabled_is_noop(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        telemetry.ENV_ENDPOINT,
        telemetry.ENV_HEADERS,
        telemetry.ENV_USER,
        telemetry.ENV_PASSWORD,
    ):
        monkeypatch.delenv(var, raising=False)

    telem = telemetry.setup()
    assert not telem.enabled
    assert telem.log_handler is None
    telem.shutdown()
    telem.shutdown()


def test_new_telemetry_exports_logs_metrics_and_traces_with_auth() -> None:
    lock = threading.Lock()
    received: dict[str, list[str | None]] = {}

    class CollectorHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            with lock:
                received.setdefault(self.path, []).append(self.headers.get("Authorization"))
            self.send_response(200)
            self.end_headers()

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), CollectorHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        telem = telemetry.new_telemetry(
            telemetry.OtlpConfig(
                endpoint=f"http://127.0.0.1:{port}",
                headers={"Authorization": "Basic abc"},
            ),
            service="test-recipin",
            register_globals=False,
            instrument_requests=True,
        )
        assert telem.enabled
        assert telem.tracer_provider is not None
        assert telem.meter_provider is not None
        assert telem.log_handler is not None

        test_logger = logging.getLogger("recipes.test.otlp_export")
        test_logger.setLevel(logging.INFO)
        test_logger.addHandler(telem.log_handler)
        try:
            with telem.tracer_provider.get_tracer("test").start_as_current_span("work"):
                test_logger.info("hello collector", extra={"recipe_id": 1})
            telem.meter_provider.get_meter("test").create_counter("test_total").add(1)
        finally:
            test_logger.removeHandler(telem.log_handler)

        telem.shutdown()
    finally:
        server.shutdown()
        server.server_close()

    for path in (telemetry.LOGS_PATH, telemetry.TRACES_PATH, telemetry.METRICS_PATH):
        assert received.get(path), f"expected at least one POST to {path}"
        assert all(auth == "Basic abc" for auth in received[path])


def test_request_logs_correlate_with_trace_and_db_spans(
    tmp_path: Any,
    use_db: Any,
    sample: dict[str, Any],
    scrape_returns: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_db(tmp_path / "telemetry.db")
    scrape_returns(sample)

    span_exporter = InMemorySpanExporter()
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))

    metric_reader = InMemoryMetricReader()
    meter_provider = MeterProvider(metric_readers=[metric_reader])

    log_exporter = InMemoryLogRecordExporter()
    logger_provider = LoggerProvider()
    logger_provider.add_log_record_processor(SimpleLogRecordProcessor(log_exporter))
    log_handler = telemetry.OtlpLoggingHandler(logger_provider, level=logging.INFO)

    monkeypatch.setattr(trace, "get_tracer", tracer_provider.get_tracer)
    monkeypatch.setattr(metrics, "get_meter_provider", lambda: meter_provider)

    root_logger = logging.getLogger()
    prev_level = root_logger.level
    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(log_handler)
    try:
        test_app = create_app(
            tracer_provider=tracer_provider,
            meter_provider=meter_provider,
            manage_telemetry=False,
        )
        with TestClient(test_app) as test_client:
            assert test_client.get("/api/health").status_code == 200
            assert test_client.get("/api/recipes").status_code == 200
            assert test_client.post("/api/recipes", json={"url": URL}).status_code == 201
    finally:
        root_logger.removeHandler(log_handler)
        root_logger.setLevel(prev_level)

    spans = span_exporter.get_finished_spans()
    span_names = [s.name for s in spans]
    assert "GET /api/health" not in span_names
    assert "GET /api/recipes" in span_names
    assert "POST /api/recipes" in span_names
    assert not any("http send" in name or "http receive" in name for name in span_names)

    expected_db = "postgresql" if TEST_DATABASE_URL else "sqlite"
    db_spans = [s for s in spans if (s.attributes or {}).get("db.system.name") == expected_db]
    assert db_spans
    assert any((s.attributes or {}).get("db.operation.name") == "SELECT" for s in db_spans)

    get_span = next(s for s in spans if s.name == "GET /api/recipes")
    assert get_span.context is not None

    exported_logs = log_exporter.get_finished_logs()
    request_logs = [entry for entry in exported_logs if entry.log_record.body == "request"]
    assert not any((entry.log_record.attributes or {}).get("path") == "/api/health" for entry in request_logs)

    get_log = next(
        entry for entry in request_logs if (entry.log_record.attributes or {}).get("path") == "/api/recipes"
    )
    attrs = get_log.log_record.attributes or {}
    assert attrs["method"] == "GET"
    assert attrs["route"] == "/api/recipes"
    assert attrs["status"] == 200
    assert isinstance(attrs["request_id"], str) and attrs["request_id"]
    assert get_log.log_record.trace_id == get_span.context.trace_id
    assert get_log.log_record.span_id == get_span.context.span_id

    metrics_data = metric_reader.get_metrics_data()
    assert metrics_data is not None
    metric_names = {
        metric.name
        for rm in metrics_data.resource_metrics
        for sm in rm.scope_metrics
        for metric in sm.metrics
    }
    assert {
        "recipin.http.request.duration",
        "recipin.db.operation.duration",
        "recipin.recipes.imported",
        "recipin.scraper.duration",
    }.issubset(metric_names)


def test_otlp_logging_handler_filters_internal_and_captures_exceptions() -> None:
    log_exporter = InMemoryLogRecordExporter()
    logger_provider = LoggerProvider()
    logger_provider.add_log_record_processor(SimpleLogRecordProcessor(log_exporter))
    handler = telemetry.OtlpLoggingHandler(logger_provider, level=logging.INFO)

    otel_internal = logging.getLogger("opentelemetry.exporter.test")
    app_logger = logging.getLogger("recipes.test.exceptions")
    otel_internal.addHandler(handler)
    app_logger.addHandler(handler)
    try:
        otel_internal.warning("should be ignored")
        try:
            raise ValueError("bad input")
        except ValueError:
            app_logger.exception("operation failed", extra={"site": "example.com"})
    finally:
        otel_internal.removeHandler(handler)
        app_logger.removeHandler(handler)

    exported = log_exporter.get_finished_logs()
    assert len(exported) == 1
    record = exported[0].log_record
    attrs = record.attributes or {}
    assert record.body == "operation failed"
    assert attrs["site"] == "example.com"
    assert attrs["exception.type"] == "ValueError"
    assert attrs["exception.message"] == "bad input"
