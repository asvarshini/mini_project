
class EvidenceCollector:

    def collect(self, telemetry_records, anomaly_results):

        evidence = []

        if anomaly_results is not None and not anomaly_results.empty:

            anomalies = anomaly_results[
                anomaly_results["is_anomaly"] == True
            ]

            for _, row in anomalies.iterrows():

                evidence.append({
                    "evidence_type": "anomaly",
                    "service": row.get("service"),
                    "metric": row.get("name"),
                    "anomaly_score": float(
                        row.get("anomaly_score", 0)
                    ),
                    "timestamp": str(row.get("timestamp", "")),
                    "trace_id": row.get("trace_id")
                })

        for record in telemetry_records:

            signal_type = str(
                record.get("signal_type", "")
            ).lower()

            status = str(
                record.get("status", "")
            ).lower()

            name = str(
                record.get("name", "")
            ).lower()

            is_failure = (
                status in {"error", "timeout", "failed"}
                or "timeout" in name
                or "failure" in name
                or "error" in name
            )

            if not is_failure:
                continue

            evidence.append({
                "evidence_type": (
                    "failure_event"
                    if signal_type == "event"
                    else "failure_log"
                ),
                "service": record.get("service"),
                "name": record.get("name"),
                "message": record.get("message"),
                "status": status,
                "timestamp": record.get("timestamp"),
                "trace_id": record.get("trace_id"),
                "attributes": record.get("attributes") or {}
            })

        unique = []
        seen = set()

        for item in evidence:
            key = (
                item.get("evidence_type"),
                item.get("service"),
                item.get("metric") or item.get("name"),
                item.get("timestamp"),
                item.get("trace_id")
            )

            if key not in seen:
                seen.add(key)
                unique.append(item)

        return unique
