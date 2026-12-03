# Development-only storage. Replace with PostgreSQL before production use.
applications: dict[str, dict] = {}
telemetry_records: dict[str, list[dict]] = {}
