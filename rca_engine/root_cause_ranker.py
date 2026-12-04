
from collections import defaultdict


class RootCauseRanker:

    def __init__(self):
        self.weights = {
            "anomaly": 0.45,
            "failure_event": 0.40,
            "dependency": 0.10,
            "temporal": 0.05
        }

    def anomaly_severity(self, score):
        try:
            score = float(score)
        except (TypeError, ValueError):
            return 0.0

        # Isolation Forest: more negative = more anomalous.
        return min(max(-score / 0.5, 0.0), 1.0)

    def rank(self, evidence, dependency_graph):

        anomaly_values = defaultdict(list)
        failure_values = defaultdict(list)
        reasons = defaultdict(list)
        trace_ids = defaultdict(set)
        timestamps = defaultdict(list)

        for item in evidence:
            service = item.get("service")
            if not service:
                continue

            if item.get("trace_id"):
                trace_ids[service].add(str(item["trace_id"]))

            timestamp = item.get("timestamp")
            if timestamp:
                timestamps[service].append(str(timestamp))

            evidence_type = item.get("evidence_type")

            if evidence_type == "anomaly":
                severity = self.anomaly_severity(
                    item.get("anomaly_score")
                )
                anomaly_values[service].append(severity)

                reasons[service].append({
                    "evidence": "Anomalous metric",
                    "metric": item.get("metric"),
                    "severity": round(severity, 4)
                })

            elif evidence_type in {"failure_event", "failure_log"}:
                name = str(item.get("name", "")).lower()
                status = str(item.get("status", "")).lower()

                is_failure = (
                    status in {"error", "timeout", "failed"}
                    or "timeout" in name
                    or "failure" in name
                    or "error" in name
                )

                if is_failure:
                    failure_values[service].append(item)

                    reasons[service].append({
                        "evidence": "Failure event",
                        "event": item.get("name"),
                        "status": status or None
                    })

        services = set(anomaly_values) | set(failure_values)

        if not services:
            return []

        raw_scores = defaultdict(float)

        for service in services:

            # Average anomaly severity avoids rewarding
            # a service merely for having many repeated rows.
            if anomaly_values[service]:
                anomaly_strength = sum(
                    anomaly_values[service]
                ) / len(anomaly_values[service])

                raw_scores[service] += (
                    self.weights["anomaly"] * anomaly_strength
                )

            # Failure evidence is capped at one contribution.
            if failure_values[service]:
                raw_scores[service] += self.weights["failure_event"]

                reasons[service].append({
                    "evidence": "Failure event count",
                    "count": len(failure_values[service]),
                    "note": "Repeated events are capped in scoring"
                })

            if timestamps[service]:
                reasons[service].append({
                    "evidence": "First recorded evidence",
                    "timestamp": min(timestamps[service])
                })

        # Dependency relationships are supporting context only.
        for caller, dependency, data in dependency_graph.edges(data=True):
            if caller in services and dependency in services:
                reasons[dependency].append({
                    "evidence": "Related declared or observed dependency",
                    "related_service": caller,
                    "relationship": data.get("evidence"),
                    "scoring_effect": 0
                })

        maximum = max(raw_scores.values(), default=0)

        results = []

        for service in services:
            raw = raw_scores[service]
            normalized = raw / maximum * 100 if maximum else 0

            results.append({
                "service": service,
                "score": round(normalized, 2),
                "raw_score": round(raw, 4),
                "reasons": reasons[service],
                "trace_ids": sorted(trace_ids[service]),
                "hypothesis": (
                    f"{service} is a probable root-cause candidate "
                    "based on the collected evidence."
                ),
                "uncertainty": (
                    "This is a heuristic ranking, not a probability "
                    "or proof of causation."
                )
            })

        results.sort(key=lambda x: x["score"], reverse=True)

        for index, result in enumerate(results, start=1):
            result["rank"] = index

        return results
