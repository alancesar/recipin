"""OpenTelemetry setup: OTLP/HTTP export for logs, traces and metrics.

Opt-in: export turns on only when ``OTEL_EXPORTER_OTLP_ENDPOINT`` and
credentials (``OTEL_USER``/``OTEL_PASSWORD`` or ``OTEL_EXPORTER_OTLP_HEADERS``
with ``Authorization``) are both set. Without them, the app logs only to stdout
and exports nothing.
"""

from __future__ import annotations

import base64
import contextlib
import logging
import math
import os
import re
import sys
import time
from collections.abc import Mapping, Sequence
from importlib.metadata import PackageNotFoundError, version
from typing import Any, NamedTuple

from opentelemetry import context as otel_context
from opentelemetry import logs, metrics, propagate, trace
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.requests import RequestsInstrumentor
from opentelemetry.logs import SeverityNumber
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.util.types import AttributeValue

ENV_ENDPOINT = "OTEL_EXPORTER_OTLP_ENDPOINT"
ENV_HEADERS = "OTEL_EXPORTER_OTLP_HEADERS"
ENV_USER = "OTEL_USER"
ENV_PASSWORD = "OTEL_PASSWORD"
ENV_SERVICE_NAME = "OTEL_SERVICE_NAME"
ENV_TRACES_SAMPLER_ARG = "OTEL_TRACES_SAMPLER_ARG"

DEFAULT_SERVICE_NAME = "recipin"
LOGS_PATH = "/v1/logs"
TRACES_PATH = "/v1/traces"
METRICS_PATH = "/v1/metrics"
METRICS_PERIOD_MS = 15_000
SHUTDOWN_TIMEOUT_MS = 10_000

_STDOUT_HANDLER_ATTR = "_recipin_stdout_handler"

# Built-in LogRecord attributes that should not be duplicated as custom OTLP attributes.
_STANDARD_LOG_ATTRS = frozenset(
    logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys() | {"message", "asctime", "taskName"}
)

_LEVEL_TO_SEVERITY: tuple[tuple[int, SeverityNumber], ...] = (
    (logging.CRITICAL, SeverityNumber.FATAL),
    (logging.ERROR, SeverityNumber.ERROR),
    (logging.WARNING, SeverityNumber.WARN),
    (logging.INFO, SeverityNumber.INFO),
    (logging.DEBUG, SeverityNumber.DEBUG),
)


class OtlpConfig(NamedTuple):
    """OTLP/HTTP destination and headers."""

    endpoint: str
    headers: dict[str, str]


def parse_headers(raw: str) -> dict[str, str]:
    """Parses ``OTEL_EXPORTER_OTLP_HEADERS`` (``k=v,k2=v2``), keeping ``=`` inside values."""
    headers: dict[str, str] = {}
    for pair in raw.split(","):
        key, sep, value = pair.partition("=")
        if not sep:
            continue
        key = key.strip()
        if key:
            headers[key] = value.strip()
    return headers


def config_from_env(env: Mapping[str, str] | None = None) -> OtlpConfig | None:
    """Reads ``OTEL_*`` variables. Returns ``None`` unless endpoint and auth are both set."""
    source = os.environ if env is None else env
    endpoint = source.get(ENV_ENDPOINT, "").strip().rstrip("/")
    headers = parse_headers(source.get(ENV_HEADERS, ""))

    has_auth = any(key.lower() == "authorization" for key in headers)
    user = source.get(ENV_USER, "")
    password = source.get(ENV_PASSWORD, "")
    if not has_auth and user and password:
        token = base64.b64encode(f"{user}:{password}".encode()).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
        has_auth = True

    if not endpoint or not has_auth:
        return None
    return OtlpConfig(endpoint=endpoint, headers=headers)


def sampler_ratio(env: Mapping[str, str] | None = None) -> float:
    """Reads ``OTEL_TRACES_SAMPLER_ARG``, falling back to ``1.0`` if unset or outside ``[0, 1]``."""
    source = os.environ if env is None else env
    raw = source.get(ENV_TRACES_SAMPLER_ARG, "").strip()
    if not raw:
        return 1.0
    try:
        ratio = float(raw)
    except ValueError:
        return 1.0
    if not math.isfinite(ratio) or ratio < 0.0 or ratio > 1.0:
        return 1.0
    return ratio


def service_name(default: str = DEFAULT_SERVICE_NAME, env: Mapping[str, str] | None = None) -> str:
    """Returns ``OTEL_SERVICE_NAME`` when set, otherwise ``default``."""
    source = os.environ if env is None else env
    return source.get(ENV_SERVICE_NAME, "").strip() or default


def _package_version() -> str:
    try:
        return version("recipes")
    except PackageNotFoundError:
        return "0.0.0"


def _severity_for(levelno: int) -> SeverityNumber:
    for threshold, severity in _LEVEL_TO_SEVERITY:
        if levelno >= threshold:
            return severity
    return SeverityNumber.TRACE


def _coerce_attribute(value: Any) -> AttributeValue:
    if isinstance(value, (bool, str, bytes, int, float)):
        return value
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        items = list(value)
        if not items:
            return []
        if all(isinstance(item, bool) for item in items):
            return items
        if all(isinstance(item, int) and not isinstance(item, bool) for item in items):
            return items
        if all(isinstance(item, float) for item in items):
            return items
        if all(isinstance(item, str) for item in items):
            return items
        return [str(item) for item in items]
    return str(value)


class OtlpLoggingHandler(logging.Handler):
    """Bridges standard Python ``logging`` records into an OpenTelemetry ``LoggerProvider``."""

    def __init__(self, logger_provider: LoggerProvider, level: int = logging.INFO) -> None:
        super().__init__(level=level)
        self._logger_provider = logger_provider

    def emit(self, record: logging.LogRecord) -> None:
        # Never re-emit OpenTelemetry's own internal exporter diagnostics.
        if record.name.startswith("opentelemetry."):
            return
        try:
            otel_logger = self._logger_provider.get_logger(record.name)
            attributes: dict[str, AttributeValue] = {
                "logger.name": record.name,
                "code.file.path": record.pathname,
                "code.function.name": record.funcName,
                "code.line.number": record.lineno,
            }
            for key, value in record.__dict__.items():
                if key not in _STANDARD_LOG_ATTRS and value is not None:
                    attributes[key] = _coerce_attribute(value)

            exc: BaseException | None = None
            if record.exc_info and isinstance(record.exc_info, tuple):
                exc_value = record.exc_info[1]
                if isinstance(exc_value, BaseException):
                    exc = exc_value

            otel_logger.emit(
                timestamp=int(record.created * 1_000_000_000),
                observed_timestamp=time.time_ns(),
                context=otel_context.get_current(),
                severity_number=_severity_for(record.levelno),
                severity_text=record.levelname,
                body=record.getMessage(),
                attributes=attributes,
                exception=exc,
            )
        except Exception:
            self.handleError(record)


class Telemetry:
    """Owns the OTLP providers and instrumentation. Safe to use as a no-op when disabled."""

    def __init__(
        self,
        *,
        tracer_provider: TracerProvider | None = None,
        meter_provider: MeterProvider | None = None,
        logger_provider: LoggerProvider | None = None,
        log_handler: logging.Handler | None = None,
        requests_instrumented: bool = False,
    ) -> None:
        self.tracer_provider = tracer_provider
        self.meter_provider = meter_provider
        self.logger_provider = logger_provider
        self.log_handler = log_handler
        self._requests_instrumented = requests_instrumented
        self._closed = False

    @property
    def enabled(self) -> bool:
        return self.tracer_provider is not None

    def shutdown(self) -> None:
        """Flushes and shuts down all active providers. Idempotent and safe when disabled."""
        if self._closed:
            return
        self._closed = True

        if self.log_handler is not None:
            logging.getLogger().removeHandler(self.log_handler)

        if self._requests_instrumented:
            with contextlib.suppress(Exception):
                RequestsInstrumentor().uninstrument()

        for provider in (self.tracer_provider, self.meter_provider, self.logger_provider):
            if provider is None:
                continue
            with contextlib.suppress(Exception):
                provider.shutdown()


def new_telemetry(
    cfg: OtlpConfig,
    *,
    service: str | None = None,
    register_globals: bool = True,
    instrument_requests: bool = True,
) -> Telemetry:
    """Creates and starts OTLP/HTTP providers for logs, traces and metrics against ``cfg``."""
    svc = service or service_name()
    resource = Resource.create(
        {
            "service.name": svc,
            "service.version": _package_version(),
        }
    )

    log_exporter = OTLPLogExporter(
        endpoint=f"{cfg.endpoint}{LOGS_PATH}",
        headers=cfg.headers,
        timeout=SHUTDOWN_TIMEOUT_MS / 1000,
    )
    span_exporter = OTLPSpanExporter(
        endpoint=f"{cfg.endpoint}{TRACES_PATH}",
        headers=cfg.headers,
        timeout=SHUTDOWN_TIMEOUT_MS / 1000,
    )
    metric_exporter = OTLPMetricExporter(
        endpoint=f"{cfg.endpoint}{METRICS_PATH}",
        headers=cfg.headers,
        timeout=SHUTDOWN_TIMEOUT_MS / 1000,
    )

    logger_provider = LoggerProvider(resource=resource)
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(log_exporter))

    tracer_provider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(sampler_ratio())),
    )
    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))

    metric_reader = PeriodicExportingMetricReader(
        metric_exporter,
        export_interval_millis=METRICS_PERIOD_MS,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])

    if register_globals:
        trace.set_tracer_provider(tracer_provider)
        metrics.set_meter_provider(meter_provider)
        logs.set_logger_provider(logger_provider)
        propagate.set_global_textmap(
            CompositePropagator([TraceContextTextMapPropagator(), W3CBaggagePropagator()])
        )

    requests_instrumented = False
    if instrument_requests:
        instrumentor = RequestsInstrumentor()
        if not instrumentor.is_instrumented_by_opentelemetry:
            instrumentor.instrument(excluded_urls=re.escape(cfg.endpoint))
            requests_instrumented = True

    return Telemetry(
        tracer_provider=tracer_provider,
        meter_provider=meter_provider,
        logger_provider=logger_provider,
        log_handler=OtlpLoggingHandler(logger_provider, level=logging.INFO),
        requests_instrumented=requests_instrumented,
    )


def setup(*, service: str | None = None) -> Telemetry:
    """Starts OTLP exporters when the environment enables them, or returns a disabled no-op."""
    cfg = config_from_env()
    if cfg is None:
        return Telemetry()
    return new_telemetry(cfg, service=service)


def configure_logging(log_handler: logging.Handler | None = None, *, level: int = logging.INFO) -> None:
    """Configures human-readable stdout logging and attaches an optional OTLP handler."""
    root = logging.getLogger()
    root.setLevel(level)

    if not any(getattr(h, _STDOUT_HANDLER_ATTR, False) for h in root.handlers):
        stdout_handler = logging.StreamHandler(sys.stdout)
        stdout_handler.setLevel(level)
        stdout_handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s - %(message)s"))
        setattr(stdout_handler, _STDOUT_HANDLER_ATTR, True)
        root.addHandler(stdout_handler)

    for existing in list(root.handlers):
        if isinstance(existing, OtlpLoggingHandler):
            root.removeHandler(existing)

    if log_handler is not None:
        root.addHandler(log_handler)

    logging.getLogger("urllib3").setLevel(logging.WARNING)


# --- Application metrics (rebound automatically if the global MeterProvider changes) ---


class _AppMetrics:
    def __init__(self, provider: metrics.MeterProvider) -> None:
        meter = provider.get_meter("recipes")
        self.http_request_duration = meter.create_histogram(
            "recipin.http.request.duration",
            unit="s",
            description="Duration of HTTP requests handled by the API.",
        )
        self.recipes_imported = meter.create_counter(
            "recipin.recipes.imported",
            unit="1",
            description="Recipe import attempts by outcome and source site.",
        )
        self.scraper_duration = meter.create_histogram(
            "recipin.scraper.duration",
            unit="s",
            description="Time spent downloading and parsing a recipe page.",
        )
        self.db_operation_duration = meter.create_histogram(
            "recipin.db.operation.duration",
            unit="s",
            description="Duration of database SQL statements.",
        )
        self.auth_logins = meter.create_counter(
            "recipin.auth.logins",
            unit="1",
            description="OIDC login attempts by outcome.",
        )


_cached_provider: metrics.MeterProvider | None = None
_cached_metrics: _AppMetrics | None = None


def _app_metrics() -> _AppMetrics:
    global _cached_provider, _cached_metrics
    provider = metrics.get_meter_provider()
    if _cached_metrics is None or _cached_provider is not provider:
        _cached_provider = provider
        _cached_metrics = _AppMetrics(provider)
    return _cached_metrics


def record_http_request(duration_s: float, *, method: str, route: str, status_code: int) -> None:
    _app_metrics().http_request_duration.record(
        duration_s,
        {
            "http.request.method": method,
            "http.route": route,
            "http.response.status_code": status_code,
        },
    )


def record_recipe_import(*, result: str, site: str) -> None:
    _app_metrics().recipes_imported.add(1, {"result": result, "site": site})


def record_scraper_duration(duration_s: float, *, site: str, outcome: str) -> None:
    _app_metrics().scraper_duration.record(duration_s, {"site": site, "outcome": outcome})


def record_db_operation(duration_s: float, *, db_system: str, operation: str, error: bool = False) -> None:
    _app_metrics().db_operation_duration.record(
        duration_s,
        {"db.system.name": db_system, "db.operation.name": operation, "error": error},
    )


def record_auth_login(*, result: str) -> None:
    _app_metrics().auth_logins.add(1, {"result": result})
