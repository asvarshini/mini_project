from collections import defaultdict

import pandas as pd
import networkx as nx

from .diagnostic_rules import (
    SOURCE_LOCATION_UNAVAILABLE,
    diagnostic_context_from,
    effective_status,
)


class RootCauseRanker:
    """
    Transparent, evidence-based root-cause candidate ranking.

    The score is a weighted sum of normalised evidence signals. It is a
    relative ranking heuristic and is NEVER a calibrated probability.
    Weights are configurable and documented in `self.weights`.
    """

    DEFAULT_WEIGHTS = {
        "anomaly_severity": 0.22,
        "failure_event": 0.20,
        "temporal_precedence": 0.16,
        "dependency_position": 0.12,
        "downstream_impact": 0.12,
        "trace_correlation": 0.08,
        "repeated_pattern": 0.10,
    }

    def __init__(self, weights=None):
        self.weights = dict(self.DEFAULT_WEIGHTS)
        if weights:
            self.weights.update(weights)
        self.last_assessment = None

    # -----------------------------------------
    # Helpers
    # -----------------------------------------

    @staticmethod
    def anomaly_severity(score):
        try:
            score = float(score)
        except (TypeError, ValueError):
            return 0.0
        # Isolation Forest: more negative = more anomalous.
        return min(max(-score / 0.5, 0.0), 1.0)

    @staticmethod
    def _parse_ts(value):
        parsed = pd.to_datetime(value, utc=True, errors="coerce")
        return None if pd.isna(parsed) else parsed

    @staticmethod
    def _is_failure(item):
        name = str(item.get("name", "")).lower()
        status = effective_status(item)
        message = str(item.get("message", "")).lower()
        return (
            status in {"error", "timeout", "failed", "failure", "exception", "panic", "fatal"}
            or "timeout" in name
            or "failure" in name
            or "error" in name
            or "exception" in name
            or item.get("exception_type") is not None
            or "timeout" in message
            or "exception" in message
        )

    def _detail_score(self, item):
        # Prefer an explicit severity score from the detector when present.
        if item.get("severity_score") is not None:
            try:
                return min(max(float(item["severity_score"]), 0.0), 1.0)
            except (TypeError, ValueError):
                pass
        return self.anomaly_severity(item.get("anomaly_score"))

    # -----------------------------------------
    # Main ranking
    # -----------------------------------------

    def rank(self, evidence, dependency_graph, temporal=None):
        anomaly_scores = defaultdict(list)
        failure_counts = defaultdict(int)
        reasons = defaultdict(list)
        supporting = defaultdict(list)
        contradictory = defaultdict(list)
        trace_ids = defaultdict(set)
        timestamps = defaultdict(list)
        anomaly_timestamps = defaultdict(list)
        failure_timestamps = defaultdict(list)
        anomaly_rows = defaultdict(int)
        evidence_ids = defaultdict(set)
        source_contexts = defaultdict(dict)

        graph = dependency_graph
        if graph is not None and not isinstance(graph, nx.DiGraph):
            graph = getattr(graph, "graph", None)
        if graph is None:
            graph = nx.DiGraph()

        for item in evidence:
            service = item.get("service")
            if not service:
                continue

            item_id = item.get("evidence_id") or f"ev-{service}-{len(evidence_ids[service]) + 1}"
            evidence_ids[service].add(str(item_id))
            context = diagnostic_context_from(item)
            if context:
                source_contexts[service][tuple(sorted(context.items()))] = context

            if item.get("trace_id"):
                trace_ids[service].add(str(item["trace_id"]))

            parsed = self._parse_ts(item.get("timestamp"))
            if parsed is not None:
                timestamps[service].append(parsed)

            evidence_type = item.get("evidence_type")

            if evidence_type == "anomaly":
                severity = self._detail_score(item)
                anomaly_scores[service].append(severity)
                anomaly_rows[service] += 1
                if parsed is not None:
                    anomaly_timestamps[service].append(parsed)

                reasons[service].append({
                    "evidence": "Anomalous metric",
                    "metric": item.get("metric"),
                    "severity": round(severity, 4),
                    "timestamp": item.get("timestamp"),
                    "anomaly_severity": item.get("anomaly_severity"),
                })
                supporting[service].append(
                    f"Anomalous metric {item.get('metric') or 'unknown'} "
                    f"(severity {round(severity, 3)})"
                )

            elif evidence_type in {"failure_event", "failure_log"}:
                if self._is_failure(item):
                    failure_counts[service] += 1
                    if parsed is not None:
                        failure_timestamps[service].append(parsed)

                    reasons[service].append({
                        "evidence": "Failure event",
                        "event": item.get("name"),
                        "status": str(item.get("status", "")).lower() or None,
                        "timestamp": item.get("timestamp"),
                    })
                    supporting[service].append(
                        f"Failure evidence: {item.get('name') or 'failure'} "
                        f"({str(item.get('status', '')).lower() or 'no status'})"
                    )

        services = set(anomaly_scores) | set(failure_counts)

        if not services:
            self.last_assessment = {
                "status": "insufficient_evidence",
                "reason": "No anomaly or failure evidence was collected for any service.",
                "candidate_count": 0,
            }
            return []

        # First observation per service (any evidence).
        first_seen = {
            service: min(values)
            for service, values in timestamps.items()
            if values
        }

        if first_seen:
            earliest_time = min(first_seen.values())
            latest_time = max(first_seen.values())
            span_seconds = max((latest_time - earliest_time).total_seconds(), 1.0)
        else:
            earliest_time = None
            span_seconds = 1.0

        # Candidate selection: do not promote every noisy single anomaly blindly.
        candidates = set()
        for service in services:
            severity_list = anomaly_scores.get(service, [])
            max_severity = max(severity_list) if severity_list else 0.0
            if (
                failure_counts.get(service, 0) > 0
                or anomaly_rows.get(service, 0) >= 2
                or max_severity >= 0.5
            ):
                candidates.add(service)

        excluded = sorted(services - candidates)
        if excluded:
            for service in excluded:
                self._mark_excluded(service, reasons)

        if not candidates:
            self.last_assessment = {
                "status": "insufficient_evidence",
                "reason": (
                    "Only isolated weak anomaly observations were found; "
                    "evidence is not sufficient to rank a root-cause candidate."
                ),
                "candidate_count": 0,
                "excluded_services": excluded,
            }
            return []

        affected = set(candidates)

        # Graph relationships among affected services.
        def successors(service):
            return set(graph.successors(service)) if service in graph else set()

        def predecessors(service):
            return set(graph.predecessors(service)) if service in graph else set()

        # Shared trace ids per service with other affected services.
        all_trace_ids = set()
        for service in affected:
            all_trace_ids |= trace_ids[service]

        component_scores = {}
        raw_scores = {}

        for service in candidates:
            scores = anomaly_scores.get(service, [])
            max_severity = max(scores) if scores else 0.0
            mean_severity = (sum(scores) / len(scores)) if scores else 0.0
            # Blend strongest observation with repeat evidence, capped.
            anomaly_component = min(1.0, 0.65 * max_severity + 0.35 * mean_severity)

            # Failure evidence: capped so event spam cannot dominate.
            if failure_counts.get(service, 0) > 0:
                failure_component = min(
                    1.0, 0.85 + 0.05 * min(failure_counts[service] - 1, 3)
                )
            else:
                failure_component = 0.0

            # Temporal precedence: earliest gets 1.0, later decays.
            temporal_component = 0.0
            first_service_time = first_seen.get(service)
            if first_seen:
                if first_service_time is None:
                    first_service_time = min(first_seen.values())
                elapsed_ratio = (first_service_time - earliest_time).total_seconds() / span_seconds
                temporal_component = max(0.0, 1.0 - 0.8 * elapsed_ratio)
                # Small bonus for failure evidence appearing before its anomaly peak.
                if service in failure_timestamps and service in anomaly_timestamps:
                    if min(failure_timestamps[service]) <= min(anomaly_timestamps[service]):
                        temporal_component = min(1.0, temporal_component + 0.15)

            # Dependency position: a leaf dependency with affected callers but
            # no affected dependency of its own is a stronger root candidate.
            affected_deps = successors(service) & affected
            affected_callers = predecessors(service) & affected
            if affected_deps:
                dependency_component = max(0.05, 0.35 - 0.1 * len(affected_deps))
                contradictory[service].append(
                    "This service depends on other affected services: "
                    + ", ".join(sorted(affected_deps))
                )
            elif affected_callers:
                dependency_component = 1.0
            else:
                dependency_component = 0.35 if service in graph else 0.2

            # Impact on dependent services (callers / ancestors).
            downstream_count = 0
            try:
                downstream_count = len(affected & set(nx.ancestors(graph, service))) if service in graph else 0
            except Exception:
                downstream_count = 0
            if not downstream_count:
                downstream_count = len(affected_callers)
            downstream_component = (
                downstream_count / max(len(affected) - 1, 1) if len(affected) > 1 else 0.0
            )
            downstream_component = min(1.0, downstream_component)

            # Trace correlation with other affected services.
            shared_traces = 0
            for other in affected:
                if other == service:
                    continue
                if trace_ids[service] & trace_ids[other]:
                    shared_traces += 1
            if len(affected) > 1:
                trace_component = shared_traces / (len(affected) - 1)
            else:
                trace_component = 0.0

            # Repeated abnormal behaviour.
            distinct_windows = len(set(anomaly_timestamps.get(service, [])))
            repeat_component = min(1.0, distinct_windows / 5.0) if distinct_windows else 0.0
            if failure_counts.get(service, 0) >= 2:
                repeat_component = max(repeat_component, 0.7)

            components = {
                "anomaly_severity": round(anomaly_component, 4),
                "failure_event": round(failure_component, 4),
                "temporal_precedence": round(temporal_component, 4),
                "dependency_position": round(dependency_component, 4),
                "downstream_impact": round(downstream_component, 4),
                "trace_correlation": round(trace_component, 4),
                "repeated_pattern": round(repeat_component, 4),
            }
            component_scores[service] = components

            raw = sum(
                self.weights[key] * components[key]
                for key in self.weights
                if key in components
            )

            # Apply a transparent contradiction penalty when an affected
            # dependency was observed at or before this service's onset.
            contradiction_penalty = 1.0
            if affected_deps and any(
                first_seen.get(dep) is not None
                and first_seen.get(service) is not None
                and first_seen[dep] <= first_seen[service]
                for dep in affected_deps
            ):
                contradiction_penalty = 0.85
                components["contradiction_penalty"] = contradiction_penalty
                raw *= contradiction_penalty

            raw_scores[service] = raw

            if failure_counts.get(service, 0) > 1:
                reasons[service].append({
                    "evidence": "Failure event count",
                    "count": failure_counts[service],
                    "note": "Repeated events are capped in scoring",
                })

            if timestamps[service]:
                reasons[service].append({
                    "evidence": "First recorded evidence",
                    "timestamp": min(timestamps[service]).isoformat(),
                })

            # Dependency context (supporting and contradictory).
            for caller in sorted(affected_callers):
                data = graph[service][caller] if graph.has_edge(service, caller) else graph.get_edge_data(caller, service, {})
                reasons[service].append({
                    "evidence": "Related dependency",
                    "related_service": caller,
                    "relationship": sorted((data or {}).get("evidence_types", [])),
                })
                supporting[service].append(
                    f"Affected caller depends on this service: {caller}"
                )

            for dep in sorted(affected_deps):
                data = graph.get_edge_data(service, dep, {})
                reasons[service].append({
                    "evidence": "Related dependency",
                    "related_service": dep,
                    "relationship": sorted((data or {}).get("evidence_types", [])),
                })

            # Contradictory evidence checks.
            if failure_counts.get(service, 0) == 0 and anomalies_only_isolated(service, anomaly_rows):
                contradictory[service].append(
                    "No failure events were recorded for this service; only isolated anomalies."
                )
            if affected_deps and any(
                (first_seen.get(dep) is not None and first_seen.get(service) is not None and first_seen[dep] < first_seen[service])
                for dep in affected_deps
            ):
                contradictory[service].append(
                    "One of its dependencies showed abnormal behaviour earlier."
                )

        maximum = max(raw_scores.values(), default=0.0)

        results = []
        for service in candidates:
            raw = raw_scores[service]
            normalized = (raw / maximum * 100.0) if maximum else 0.0

            missing = []
            if failure_counts.get(service, 0) == 0:
                missing.append("No direct failure event or log for this service.")
            if not anomaly_scores.get(service):
                missing.append("No anomalous metric observations for this service.")
            if service not in graph or (
                not predecessors(service) and not successors(service)
            ):
                missing.append("No dependency relationships known for this service.")
            if trace_ids[service] and len(affected) > 1:
                others = set()
                for other in affected:
                    if other != service:
                        others |= trace_ids[other]
                if not (trace_ids[service] & others):
                    missing.append("Trace IDs are not shared with other affected services.")
            if not graph.number_of_edges():
                missing.append("Dependency graph has no edges; dependency evidence is unavailable.")

            first_abnormal_ts = None
            service_anomaly_times = anomaly_timestamps.get(service)
            service_failure_times = failure_timestamps.get(service)
            combined = (service_anomaly_times or []) + (service_failure_times or [])
            if combined:
                first_abnormal_ts = min(combined).isoformat()
            elif timestamps.get(service):
                first_abnormal_ts = min(timestamps[service]).isoformat()

            upstream = sorted(predecessors(service))
            downstream = sorted(successors(service))

            confidence_components = [c for c in component_scores[service].values() if c > 0]
            evidence_completeness = round(
                len([c for c in component_scores[service].values() if c > 0])
                / max(len(self.weights), 1),
                3,
            )

            improvement_tip = self._investigation_hint(service, failure_counts.get(service, 0), anomaly_scores.get(service, []), affected_deps)

            if service in excluded:
                continue

            explanation = self._build_explanation(
                service, component_scores[service], failure_counts.get(service, 0),
                anomaly_rows.get(service, 0), affected_callers, affected_deps
            )

            service_source_locations = list(source_contexts.get(service, {}).values())
            source_location_available = any(
                location.get("has_source_location")
                for location in service_source_locations
            )

            results.append({
                "service": service,
                "score": round(normalized, 2),
                "score_type": "relative_heuristic_ranking",
                "is_probability": False,
                "raw_score": round(raw, 4),
                "evidence_ids": sorted(evidence_ids.get(service, set())),
                "linked_evidence_count": len(evidence_ids.get(service, set())),
                "source_locations": service_source_locations,
                "source_location_available": source_location_available,
                "source_location_note": (
                    "Source context supplied by telemetry."
                    if source_location_available
                    else SOURCE_LOCATION_UNAVAILABLE
                ),
                "reasons": reasons[service],
                "supporting_evidence": sorted(set(supporting[service])),
                "contradictory_evidence": sorted(set(contradictory[service])),
                "related_dependencies": {
                    "upstream": upstream,
                    "downstream": downstream,
                },
                "first_abnormal_timestamp": first_abnormal_ts,
                "affected_services": sorted(affected),
                "trace_ids": sorted(trace_ids[service]),
                "hypothesis": (
                    f"{service} is a probable root-cause candidate "
                    "based on the collected evidence."
                ),
                "explanation": explanation,
                "missing_evidence": missing,
                "recommended_investigation": improvement_tip,
                "component_scores": component_scores[service],
                "evidence_completeness": evidence_completeness,
                "uncertainty": (
                    "This is a heuristic ranking based on available evidence, "
                    "not a probability or proof of causation."
                ),
            })

        results.sort(key=lambda item: (item["score"], item["raw_score"]), reverse=True)

        for index, result in enumerate(results, start=1):
            result["rank"] = index

        self.last_assessment = {
            "status": "evidence_found" if results else "insufficient_evidence",
            "candidate_count": len(results),
            "excluded_services": excluded,
            "weights": dict(self.weights),
            "note": (
                "Higher-ranked candidates have stronger combined evidence. "
                "Scores are relative rankings, not probabilities."
            ),
        }
        return results

    # -----------------------------------------
    # Explanation helpers
    # -----------------------------------------

    def _mark_excluded(self, service, reasons):
        reasons[service].append({
            "evidence": "Not promoted to root-cause candidate",
            "reason": "Only isolated weak anomaly observations were present.",
        })

    def _build_explanation(self, service, components, failure_count, anomaly_count, affected_callers, affected_deps):
        parts = []
        if components.get("failure_event", 0) > 0:
            parts.append(f"{failure_count} failure evidence item(s)")
        if components.get("anomaly_severity", 0) > 0:
            parts.append(f"{anomaly_count} anomalous observation(s)")
        if components.get("temporal_precedence", 0) > 0.5:
            parts.append("early abnormal onset in the incident window")
        if affected_callers:
            parts.append("affected caller(s): " + ", ".join(sorted(affected_callers)))
        if affected_deps:
            parts.append("affected dependencies: " + ", ".join(sorted(affected_deps)))

        detail = "; ".join(parts) if parts else "limited evidence"
        return f"{service} ranked from {detail}."

    def _investigation_hint(self, service, failure_count, anomaly_scores, affected_deps):
        if failure_count:
            return (
                f"Inspect failure logs and events for {service} at the earliest "
                "abnormal timestamp, then verify its dependencies."
            )
        if anomaly_scores:
            return (
                f"Compare {service} metric values with its baseline around the "
                "anomaly onset and check for related logs or traces."
            )
        return f"Collect more telemetry for {service} to confirm or reject this candidate."


def anomalies_only_isolated(service, anomaly_rows):
    return anomaly_rows.get(service, 0) == 1
