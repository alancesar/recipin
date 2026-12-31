# Observability

Telemetry is **opt-in** and targets a server-side LGTM + OpenTelemetry Collector
stack (**Loki**, **Grafana**, **Tempo**, **Prometheus/Mimir**). The backend
exports logs, traces and metrics over **OTLP/HTTP** with basic auth. Without
credentials, nothing is exported and the API only logs to stdout.

- Enable it by setting `OTEL_EXPORTER_OTLP_ENDPOINT` plus
  `OTEL_USER`/`OTEL_PASSWORD` (or `OTEL_EXPORTER_OTLP_HEADERS`); see
  [.env.example](../.env.example). Code: `backend/src/recipes/telemetry.py`.
- `OTEL_SERVICE_NAME` defaults to `recipin` and `OTEL_TRACES_SAMPLER_ARG`
  defaults to `1` (keep every trace).
- Traces cover HTTP requests (excluding `/api/health`), database queries
  (SQLite and Postgres) and outbound HTTP calls (recipe scraping and OIDC).
  Logs written during a request automatically carry `trace_id`/`span_id` so
  Grafana links Loki log lines straight to Tempo traces.
- The LGTM + Collector stack lives only on the server; this repository versions
  only Grafana's datasource and dashboard provisioning under
  [observability/grafana/provisioning/](../observability/grafana/provisioning/).
