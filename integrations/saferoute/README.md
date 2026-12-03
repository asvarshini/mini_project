# SafeRoute integration
SafeRoute is the first monitored application, not part of the RCA platform itself.

Instrumentation plan:
1. Add OpenTelemetry instrumentation to the SafeRoute FastAPI backend.
2. Capture request duration, status code, exceptions and trace context.
3. Instrument outbound calls to SerpApi and Open-Meteo.
4. Capture SQLite operation timing and lock/error events.
5. Export OTLP telemetry to the Collector.
6. Ensure secrets and personal data are not recorded.

Do not modify SafeRoute's business logic just to make the RCA engine recognize it.
