import hashlib
import json

from .diagnostic_rules import (
    SOURCE_FIELD_ALIASES,
    diagnostic_context_from,
    effective_status,
    is_failure_evidence,
)


def _clean(value):
    if hasattr(value, "item"):
        try:
            value = value.item()
        except (TypeError, ValueError):
            pass
    try:
        if value != value:  # NaN check
            return None
    except (TypeError, ValueError):
        pass
    return value


class EvidenceCollector:
    """Collects factual anomaly and failure evidence from supplied telemetry.

    Failure status may be supplied at the top level or inside `attributes`.
    Diagnostic fields such as file path, function, line number, exception type
    and stack trace are preserved only when present in the telemetry record.
    Nothing is invented when those fields are absent.
    """

    DIAGNOSTIC_FIELDS = (
        "file_path", "function_name", "line_number", "exception_type",
        "error_code", "stack_trace", "http_status", "endpoint",
        "error_message", "operation",
    )

    @staticmethod
    def _evidence_id(key):
        digest = hashlib.sha1("|".join(str(part) for part in key).encode("utf-8"))
        return f"ev-{digest.hexdigest()[:12]}"

    def _absorb_anomalies(self, anomaly_results, evidence):
        if anomaly_results is None or anomaly_results.empty:
            return
        anomalies = anomaly_results[anomaly_results["is_anomaly"] == True]  # noqa: E712

        for _, row in anomalies.iterrows():
            item = {
                "evidence_type": "anomaly",
                "service": row.get("service"),
                "metric": row.get("name"),
                "anomaly_score": float(row.get("anomaly_score", 0) or 0),
                "timestamp": str(row.get("timestamp", "")),
                "trace_id": row.get("trace_id"),
            }

            for optional in (
                "anomaly_severity",
                "severity_score",
                "robust_z",
                "baseline_median",
                "baseline_mad",
                "detection_explanation",
                "false_positive_risk",
            ):
                if optional in row.index:
                    value = _clean(row.get(optional))
                    if value is not None:
                        item[optional] = value

            details = {}
            for column in ("mean", "min", "max", "std", "count"):
                if column in row.index:
                    value = _clean(row.get(column))
                    if value is not None:
                        details[column] = value
            if details:
                item["details"] = details

            evidence.append(item)

    def _absorb_failures(self, telemetry_records, evidence):
        for record in telemetry_records:
            if not isinstance(record, dict):
                continue
            signal_type = str(record.get("signal_type", "")).lower()
            attributes = record.get("attributes") or {}
            if not isinstance(attributes, dict):
                attributes = {}

            status = effective_status(record)
            failure_probe = {
                "status": status,
                "attributes": attributes,
                "name": record.get("name"),
                "message": record.get("message"),
                "error_message": record.get("error_message") or attributes.get("error_message"),
                "exception_type": record.get("exception_type") or attributes.get("exception_type"),
            }

            has_failure_name = any(
                token in str(record.get("name", "")).lower()
                for token in ("timeout", "failure", "error", "exception")
            )
            has_exception = bool(
                failure_probe["exception_type"]
                or record.get("stack_trace")
                or attributes.get("stack_trace")
            )

            if not (is_failure_evidence(failure_probe) or has_failure_name or has_exception):
                continue

            evidence_type = (
                "failure_event" if signal_type == "event"
                else "failure_trace" if signal_type == "trace"
                else "failure_log"
            )
            item = {
                "evidence_type": evidence_type,
                "service": record.get("service"),
                "name": record.get("name"),
                "message": record.get("message"),
                "status": status or None,
                "timestamp": record.get("timestamp"),
                "trace_id": record.get("trace_id"),
                "span_id": record.get("span_id"),
                "parent_span_id": record.get("parent_span_id"),
                "attributes": attributes,
            }

            # Preserve source-code diagnostic fields from top-level or nested
            # attributes. Only copy values that actually exist.
            for field, aliases in SOURCE_FIELD_ALIASES.items():
                value = None
                for alias in aliases:
                    top = record.get(alias)
                    nested = attributes.get(alias)
                    if top not in (None, ""):
                        value = top
                        break
                    if nested not in (None, ""):
                        value = nested
                        break
                if value is not None:
                    if field in {"line_number", "http_status"}:
                        try:
                            value = int(value)
                        except (TypeError, ValueError):
                            continue
                    item[field] = value

            # Common request metadata is useful even without source location.
            if "timeout_seconds" in attributes:
                item["timeout_seconds"] = attributes.get("timeout_seconds")
            if "depends_on" in attributes:
                item["depends_on"] = attributes.get("depends_on")
            if "sample_type" in attributes:
                item["sample_type"] = attributes.get("sample_type")
            if "value" in record:
                item["value"] = record.get("value")
            if "unit" in record:
                item["unit"] = record.get("unit")

            evidence.append(item)

    @staticmethod
    def _dedupe_key(item):
        attributes = item.get("attributes") or {}
        try:
            serialized_attributes = json.dumps(attributes, sort_keys=True, default=str)
        except (TypeError, ValueError):
            serialized_attributes = str(attributes)
        return (
            item.get("evidence_type"),
            item.get("service"),
            item.get("metric") or item.get("name"),
            item.get("timestamp"),
            item.get("trace_id"),
            item.get("status"),
            item.get("message"),
            item.get("metric") or item.get("name"),
            serialized_attributes,
        )

    def collect(self, telemetry_records, anomaly_results):
        evidence = []
        self._absorb_anomalies(anomaly_results, evidence)
        self._absorb_failures(telemetry_records or [], evidence)

        unique = []
        seen = set()
        for item in evidence:
            key = self._dedupe_key(item)
            if key in seen:
                continue
            seen.add(key)
            item["evidence_id"] = self._evidence_id(key)
            context = diagnostic_context_from(item)
            if context:
                item["diagnostic_context"] = context
                item["source_location_available"] = bool(
                    context.get("has_source_location")
                )
            else:
                item["source_location_available"] = False
            unique.append(item)

        return unique
