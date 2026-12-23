from .evidence_collector import EvidenceCollector
from .temporal_analysis import TemporalAnalyzer
from .root_cause_ranker import RootCauseRanker
from .recommendation_engine import RecommendationEngine
from .failure_propagation import FailurePropagationAnalyzer
from .actionable_diagnosis import (
    build_actionable_findings,
    build_detected_problems,
    build_diagnostic_limitations,
    build_source_context,
    compute_incident_severity,
)


class RCADiagnosis:

    def __init__(self):
        self.evidence_collector = EvidenceCollector()
        self.temporal_analyzer = TemporalAnalyzer()
        self.root_cause_ranker = RootCauseRanker()
        self.recommendation_engine = RecommendationEngine()
        self.propagation_analyzer = FailurePropagationAnalyzer()

    @staticmethod
    def _serialize_value(value):
        """Convert pandas and NumPy values into JSON-friendly values."""
        if hasattr(value, "isoformat"):
            return value.isoformat()

        if hasattr(value, "item"):
            value = value.item()

        try:
            if value != value:  # NaN check
                return None
        except (TypeError, ValueError):
            pass

        if isinstance(value, (set, frozenset)):
            return sorted(value)
        return value

    def _extract_anomalies(self, anomaly_results):
        anomalies = []

        if anomaly_results is None or anomaly_results.empty:
            return anomalies

        detected = anomaly_results[anomaly_results["is_anomaly"] == True]  # noqa: E712

        for _, row in detected.iterrows():
            anomaly = {}

            field_mapping = {
                "application_id": ["application_id"],
                "service": ["service"],
                "metric": ["name", "metric"],
                "timestamp": ["timestamp", "window_start"],
                "anomaly_score": ["anomaly_score", "decision_score"],
                "anomaly_severity": ["anomaly_severity"],
                "severity_score": ["severity_score"],
                "robust_z": ["robust_z"],
                "baseline_median": ["baseline_median"],
                "baseline_mad": ["baseline_mad"],
                "detection_explanation": ["detection_explanation"],
                "trace_id": ["trace_id"],
            }

            for output_field, possible_columns in field_mapping.items():
                for column in possible_columns:
                    if column in row.index:
                        anomaly[output_field] = self._serialize_value(row[column])
                        break

            details = {}
            for column in ("mean", "min", "max", "std", "count"):
                if column in row.index:
                    details[column] = self._serialize_value(row[column])

            if details:
                anomaly["details"] = details

            anomalies.append(anomaly)

        return anomalies

    def run(
        self,
        telemetry_records,
        anomaly_results,
        dependency_graph,
        application_id=None,
        baseline_quality=None,
        dependency_graph_details=None,
    ):
        graph = dependency_graph
        if graph is not None and not hasattr(graph, "successors"):
            analyzer_graph = getattr(graph, "graph", None)
            if analyzer_graph is not None:
                if dependency_graph_details is None and hasattr(graph, "get_graph_details"):
                    dependency_graph_details = graph.get_graph_details()
                graph = analyzer_graph

        if dependency_graph_details is None:
            dependency_graph_details = {}

        evidence = self.evidence_collector.collect(
            telemetry_records, anomaly_results
        )

        temporal = self.temporal_analyzer.analyze(evidence)

        hypotheses = self.root_cause_ranker.rank(
            evidence, graph, temporal
        )

        propagation = self.propagation_analyzer.analyze(
            evidence, graph, temporal
        )

        anomalies = self._extract_anomalies(anomaly_results)

        affected_services = sorted({
            item["service"] for item in evidence if item.get("service")
        })

        assessment = self.root_cause_ranker.last_assessment or {
            "status": "insufficient_evidence",
            "reason": "Ranker did not return an assessment.",
            "candidate_count": 0,
        }

        failure_evidence = [
            item for item in evidence
            if item.get("evidence_type") in {"failure_event", "failure_log", "failure_trace"}
        ]

        if hypotheses:
            summary = (
                f"{hypotheses[0]['service']} is the highest-ranked "
                "probable root-cause candidate."
            )
            status = "evidence_found"
        elif not anomalies and not failure_evidence:
            summary = (
                "No anomalous metric observations or failure events were detected "
                "in the incident telemetry."
            )
            status = "no_anomalies_detected"
            assessment = {
                "status": "no_anomalies_detected",
                "reason": "The detector did not flag any incident observation and no failure evidence was collected.",
                "candidate_count": 0,
            }
        else:
            summary = "Insufficient evidence to identify a root cause."
            status = "insufficient_evidence"

        recommendation_context = {
            "application_id": application_id,
            "dependency_graph": dependency_graph_details,
            "propagation": propagation,
            "incident_status": status,
            "affected_services": affected_services,
            "baseline_quality": baseline_quality or {},
        }

        recommendations = self.recommendation_engine.generate(
            evidence, hypotheses, recommendation_context
        )

        detected_problems = build_detected_problems(
            evidence,
            recommendations=recommendations,
            candidates=hypotheses,
        )

        source_context = build_source_context(evidence)
        severity, severity_basis = compute_incident_severity(
            anomalies, detected_problems, hypotheses, status
        )

        actionable_findings = build_actionable_findings(
            application_id=application_id,
            candidates=hypotheses,
            recommendations=recommendations,
            evidence=evidence,
            detected_problems=detected_problems,
            incident_status=status,
        )

        limitations = build_diagnostic_limitations(
            evidence=evidence,
            source_context=source_context,
            baseline_quality=baseline_quality or {},
            dependency_graph=dependency_graph_details,
            incident_status=status,
            has_candidates=bool(hypotheses),
        )

        # Evidence-to-root-cause traceability links.
        for cause in hypotheses:
            service = cause.get("service")
            cause["recommendation_ids"] = [
                rec.get("recommendation_id") for rec in recommendations
                if rec.get("related_service") == service
            ]
            cause["actionable_finding_ids"] = [
                finding.get("finding_id") for finding in actionable_findings
                if finding.get("affected_service") == service
            ]

        anomaly_count = len(anomalies)
        failure_count = len(failure_evidence)
        if anomaly_count or failure_count:
            problem_detected = (
                f"{anomaly_count} anomalous metric observation(s) and "
                f"{failure_count} failure evidence item(s) across "
                f"{len(affected_services)} service(s)."
            )
        else:
            problem_detected = (
                "No anomalous metric observations or failure events were detected "
                "in the incident telemetry."
            )

        linked = sum(
            1 for item in evidence
            if item.get("service") and item.get("timestamp")
        )
        evidence_coverage = {
            "evidence_items": len(evidence),
            "with_service_and_timestamp": linked,
            "with_trace_id": sum(1 for item in evidence if item.get("trace_id")),
            "with_source_location": sum(
                1 for item in evidence if item.get("source_location_available")
            ),
            "anomaly_items": sum(1 for item in evidence if item.get("evidence_type") == "anomaly"),
            "failure_items": sum(
                1 for item in evidence
                if item.get("evidence_type") in {"failure_event", "failure_log", "failure_trace"}
            ),
            "services_with_evidence": len(affected_services),
        }

        return {
            "application_id": application_id,
            "incident_status": status,
            "summary": summary,
            "problem_detected": problem_detected,
            "incident_severity": severity,
            "severity": severity,
            "severity_basis": severity_basis,
            "affected_services": affected_services,
            "anomalies": anomalies,
            "detected_problems": detected_problems,
            "evidence_count": len(evidence),
            "evidence": evidence,
            "evidence_coverage": evidence_coverage,
            "timeline": temporal["timeline"],
            "first_evidence": temporal["first_evidence"],
            "last_evidence": temporal["last_evidence"],
            "first_abnormal": temporal.get("first_abnormal"),
            "first_failure": temporal["first_failure"],
            "last_failure": temporal["last_failure"],
            "temporal_analysis": {
                "service_anomaly_onset": temporal.get("service_anomaly_onset", {}),
                "service_failure_onset": temporal.get("service_failure_onset", {}),
                "onset_deltas": temporal.get("onset_deltas", []),
                "trace_ids": temporal.get("trace_ids", []),
                "chronology_note": temporal.get("chronology_note"),
            },
            "failure_propagation": propagation,
            "root_cause_assessment": assessment,
            "probable_root_causes": hypotheses,
            "recommendations": recommendations,
            "actionable_findings": actionable_findings,
            "source_context": source_context,
            "diagnostic_limitations": limitations,
            "confidence_note": (
                "Scores are relative heuristic rankings, not "
                "probabilities. Correlation does not establish causation."
            ),
        }
