import pandas as pd


class TemporalAnalyzer:
    """
    Builds a chronological incident timeline from collected evidence.

    Observed chronology is kept separate from inferred causal relationships.
    """

    FAILURE_TYPES = {"failure_event", "failure_log"}

    @staticmethod
    def _parse(value):
        return pd.to_datetime(value, utc=True, errors="coerce")

    @staticmethod
    def _to_iso(value):
        if value is None or pd.isna(value):
            return None
        return value.isoformat()

    def analyze(self, evidence):
        timeline = []
        service_anomaly_onset = {}
        service_failure_onset = {}

        for item in evidence:
            timestamp = self._parse(item.get("timestamp"))

            if pd.isna(timestamp):
                continue

            entry = item.copy()
            entry["timestamp"] = timestamp.isoformat()
            entry["is_failure"] = entry.get("evidence_type") in self.FAILURE_TYPES
            entry["_parsed"] = timestamp
            timeline.append(entry)

        timeline.sort(key=lambda x: x["_parsed"])

        for entry in timeline:
            service = entry.get("service")
            if not service:
                continue

            timestamps = service_anomaly_onset.setdefault(service, [])
            if entry.get("evidence_type") == "anomaly":
                timestamps.append(entry["timestamp"])

            if entry["is_failure"]:
                service_failure_onset.setdefault(service, []).append(
                    entry["timestamp"]
                )

        failures = [item for item in timeline if item["is_failure"]]

        def _first(mapping):
            result = {}
            for service, values in mapping.items():
                if values:
                    result[service] = min(values)
            return result

        anomaly_onsets = _first(service_anomaly_onset)
        failure_onsets = _first(service_failure_onset)

        first_abnormal = None
        if anomaly_onsets:
            first_abnormal = min(anomaly_onsets.values())

        # Pairwise time differences between the first abnormal observation
        # of each service. Positive delta means the second service is later.
        onset_deltas = []
        services_sorted = sorted(
            anomaly_onsets.items(), key=lambda pair: pair[1]
        )

        for index, (service_a, time_a) in enumerate(services_sorted):
            parsed_a = self._parse(time_a)
            for service_b, time_b in services_sorted[index + 1:]:
                parsed_b = self._parse(time_b)
                if pd.isna(parsed_a) or pd.isna(parsed_b):
                    continue
                delta = (parsed_b - parsed_a).total_seconds()
                onset_deltas.append({
                    "earlier_service": service_a,
                    "later_service": service_b,
                    "earlier_at": time_a,
                    "later_at": time_b,
                    "delta_seconds": round(delta, 3),
                })

        ordered = []
        for entry in timeline:
            clean = {k: v for k, v in entry.items() if not k.startswith("_")}
            ordered.append(clean)

        return {
            "timeline": ordered,
            "first_evidence": ordered[0]["timestamp"] if ordered else None,
            "last_evidence": ordered[-1]["timestamp"] if ordered else None,
            "first_abnormal": first_abnormal,
            "first_failure": (
                failures[0]["timestamp"] if failures else None
            ),
            "last_failure": (
                failures[-1]["timestamp"] if failures else None
            ),
            "service_anomaly_onset": anomaly_onsets,
            "service_failure_onset": failure_onsets,
            "onset_deltas": onset_deltas,
            "same_incident_window": bool(ordered),
            "trace_ids": sorted({
                str(item.get("trace_id"))
                for item in ordered
                if item.get("trace_id")
            }),
            "chronology_note": (
                "Timeline entries are observed telemetry events sorted by "
                "timestamp. Ordering does not by itself prove causation."
            ),
        }
