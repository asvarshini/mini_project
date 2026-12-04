
from .evidence_collector import EvidenceCollector
from .temporal_analysis import TemporalAnalyzer
from .root_cause_ranker import RootCauseRanker
from .recommendation_engine import RecommendationEngine


class RCADiagnosis:

    def __init__(self):
        self.evidence_collector = EvidenceCollector()
        self.temporal_analyzer = TemporalAnalyzer()
        self.root_cause_ranker = RootCauseRanker()
        self.recommendation_engine = RecommendationEngine()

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

        return value

    def _extract_anomalies(self, anomaly_results):

        anomalies = []

        if anomaly_results is None or anomaly_results.empty:
            return anomalies

        detected = anomaly_results[
            anomaly_results["is_anomaly"] == True
        ]

        for _, row in detected.iterrows():

            anomaly = {}

            # Preserve useful identifiers when available
            field_mapping = {
                "application_id": ["application_id"],
                "service": ["service"],
                "metric": ["name", "metric"],
                "timestamp": ["timestamp", "window_start"],
                "anomaly_score": ["decision_score"]
            }

            for output_field, possible_columns in field_mapping.items():

                for column in possible_columns:

                    if column in row.index:
                        anomaly[output_field] = self._serialize_value(
                            row[column]
                        )
                        break

            # Include available metric measurements
            details = {}

            for column in ("mean", "min", "max", "std", "count"):
                if column in row.index:
                    details[column] = self._serialize_value(row[column])

            if details:
                anomaly["details"] = details

            anomalies.append(anomaly)

        return anomalies

    def run(self, telemetry_records, anomaly_results, dependency_graph):

        evidence = self.evidence_collector.collect(
            telemetry_records,
            anomaly_results
        )

        temporal = self.temporal_analyzer.analyze(evidence)

        hypotheses = self.root_cause_ranker.rank(
            evidence,
            dependency_graph
        )

        anomalies = self._extract_anomalies(anomaly_results)

        affected_services = sorted({
            item["service"]
            for item in evidence
            if item.get("service")
        })

        if hypotheses:
            summary = (
                f"{hypotheses[0]['service']} is the highest-ranked "
                "probable root-cause candidate."
            )
            status = "evidence_found"
        else:
            summary = "Insufficient evidence to identify a root cause."
            status = "insufficient_evidence"

        recommendations = self.recommendation_engine.generate(
            evidence,
            hypotheses
        )

        return {
            "incident_status": status,
            "summary": summary,
            "affected_services": affected_services,
            "anomalies": anomalies,
            "evidence_count": len(evidence),
            "evidence": evidence,
            "timeline": temporal["timeline"],
            "first_evidence": temporal["first_evidence"],
            "last_evidence": temporal["last_evidence"],
            "first_failure": temporal["first_failure"],
            "last_failure": temporal["last_failure"],
            "probable_root_causes": hypotheses,
            "recommendations": recommendations,
            "confidence_note": (
                "Scores are relative heuristic rankings, not "
                "probabilities. Correlation does not establish causation."
            )
        }

