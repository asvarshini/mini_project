import sys
from pathlib import Path

import pandas as pd

# -----------------------------------------
# PROJECT IMPORTS
# -----------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "preprocessing"))
sys.path.insert(0, str(PROJECT_ROOT / "anomaly_detection"))
sys.path.insert(0, str(PROJECT_ROOT / "dependency_analysis"))

from preprocessing.preprocessor import (
    validate_telemetry,
    aggregate_metrics,
    extract_features,
)
from anomaly_detection.isolation_forest import AnomalyDetector
from dependency_analysis.dependency_graph import DependencyAnalyzer
from rca_engine.diagnosis import RCADiagnosis
from rca_engine.recommendation_engine import RecommendationEngine
from explanation_engine.explanation_engine import ExplanationEngine

ANALYSIS_VERSION = "2.1"


def _empty_anomaly_frame():
    return pd.DataFrame(
        columns=[
            "application_id", "service", "name", "timestamp",
            "mean", "min", "max", "std", "count", "hour", "minute",
            "anomaly_score", "is_anomaly", "anomaly_severity", "severity_score",
            "robust_z", "baseline_median", "baseline_mad", "detection_explanation",
        ]
    )


# -----------------------------------------
# MAIN RCA PIPELINE
# -----------------------------------------

def run_rca(telemetry_records, normal_baseline_records=None, contamination=0.10):
    if not telemetry_records:
        raise ValueError("Telemetry records cannot be empty.")

    if not normal_baseline_records:
        raise ValueError(
            "Normal baseline records are required. "
            "Pass representative normal telemetry separately."
        )

    # -------------------------------------
    # 1. VALIDATE TELEMETRY
    # -------------------------------------

    normal_df = validate_telemetry(normal_baseline_records)
    incoming_df = validate_telemetry(telemetry_records)

    # -------------------------------------
    # 2. SEPARATE METRIC RECORDS
    # -------------------------------------

    normal_metrics = normal_df[normal_df["signal_type"] == "metric"].copy()
    incoming_metrics = incoming_df[incoming_df["signal_type"] == "metric"].copy()

    if normal_metrics.empty:
        raise ValueError("Normal baseline contains no metric records.")

    if incoming_metrics.empty:
        raise ValueError("Incoming telemetry contains no metric records.")

    # -------------------------------------
    # 3. AGGREGATE METRICS
    # -------------------------------------

    normal_aggregated = aggregate_metrics(normal_metrics)
    incoming_aggregated = aggregate_metrics(incoming_metrics)

    # -------------------------------------
    # 4. EXTRACT FEATURES
    # -------------------------------------

    normal_features = extract_features(normal_aggregated)
    incoming_features = extract_features(incoming_aggregated)

    if normal_features.empty or incoming_features.empty:
        raise ValueError("Feature extraction returned empty data.")

    # -------------------------------------
    # 5. DETECT ANOMALIES
    # -------------------------------------

    detector = AnomalyDetector(
        contamination=contamination,
        min_baseline_samples=5,
    )
    baseline_quality = detector.assess_baseline_quality(normal_features)

    insufficient_baseline = len(normal_features) < detector.min_baseline_samples

    if insufficient_baseline:
        anomaly_results = _empty_anomaly_frame()
    else:
        detector.fit(normal_features)
        anomaly_results = detector.predict(incoming_features)

    # -------------------------------------
    # 6. BUILD DEPENDENCY GRAPH
    # -------------------------------------

    dependency_analyzer = DependencyAnalyzer()
    graph = dependency_analyzer.build_graph(telemetry_records)

    # -------------------------------------
    # 7. GENERATE RCA DIAGNOSIS
    # -------------------------------------

    rca = RCADiagnosis()

    application_id = next(
        (
            record.get("application_id")
            for record in telemetry_records
            if record.get("application_id")
        ),
        None,
    )

    dependency_details = dependency_analyzer.get_graph_details()

    diagnosis = rca.run(
        telemetry_records=telemetry_records,
        anomaly_results=anomaly_results,
        dependency_graph=graph,
        application_id=application_id,
        baseline_quality=baseline_quality,
        dependency_graph_details=dependency_details,
    )

    # -------------------------------------
    # 8. ADD PIPELINE METADATA
    # -------------------------------------

    diagnosis["application_id"] = application_id
    diagnosis["dependency_graph"] = dependency_details

    baseline_feature_rows = len(normal_features)

    # Backward-compatible baseline_quality shape + richer quality fields.
    baseline_quality_summary = {
        "status": baseline_quality["status"],
        "feature_rows": baseline_feature_rows,
        "recommended_minimum": 20,
        "message": baseline_quality["message"],
        "reliable": baseline_quality["reliable"],
        "warnings": baseline_quality["warnings"],
    }

    detected_anomalies = (
        int(anomaly_results["is_anomaly"].sum())
        if not anomaly_results.empty else 0
    )

    diagnosis["pipeline_metadata"] = {
        "analysis_version": ANALYSIS_VERSION,
        "input_records": len(telemetry_records),
        "baseline_records": len(normal_baseline_records),
        "input_metric_records": int(len(incoming_metrics)),
        "input_event_records": int(
            (incoming_df["signal_type"] == "event").sum()
        ),
        "baseline_metric_records": int(len(normal_metrics)),
        "normal_feature_rows": baseline_feature_rows,
        "incoming_feature_rows": len(incoming_features),
        "detected_anomalies": detected_anomalies,
        "non_anomalous_observations": int(len(incoming_features)) - detected_anomalies,
        "excluded_from_detector": int(len(telemetry_records)) - int(len(incoming_features)),
        "dependency_services": graph.number_of_nodes(),
        "dependency_relationships": graph.number_of_edges(),
        "baseline_quality": baseline_quality_summary,
        "contamination": contamination,
        "detector": "isolation_forest+robust_z_severity",
    }

    if insufficient_baseline:
        # Do not present misleading root-cause rankings from an inadequate baseline.
        from rca_engine.actionable_diagnosis import (
            build_actionable_findings,
            build_diagnostic_limitations,
        )

        diagnosis["probable_root_causes"] = []
        diagnosis["incident_status"] = "insufficient_baseline"
        diagnosis["summary"] = (
            "Baseline data is insufficient for reliable anomaly detection. "
            "Collect more healthy telemetry before ranking root causes."
        )
        diagnosis["root_cause_assessment"] = {
            "status": "insufficient_baseline",
            "candidate_count": 0,
            "reason": (
                f"Baseline has {len(normal_features)} feature rows; at least "
                f"{detector.min_baseline_samples} are required."
            ),
        }
        diagnosis["anomalies"] = []
        diagnosis["severity"] = "unknown"
        diagnosis["incident_severity"] = "unknown"
        diagnosis["severity_basis"] = (
            "Baseline data is insufficient for a reliable severity classification."
        )
        diagnosis["recommendations"] = rca.recommendation_engine.generate(
            [],
            [],
            {
                "application_id": application_id,
                "dependency_graph": diagnosis["dependency_graph"],
                "baseline_quality": baseline_quality_summary,
                "pipeline_metadata": diagnosis["pipeline_metadata"],
                "incident_status": "insufficient_baseline",
            },
        )
        diagnosis["actionable_findings"] = build_actionable_findings(
            application_id=application_id,
            candidates=[],
            recommendations=diagnosis["recommendations"],
            evidence=diagnosis.get("evidence", []),
            detected_problems=diagnosis.get("detected_problems", []),
            incident_status="insufficient_baseline",
        )
        diagnosis["diagnostic_limitations"] = build_diagnostic_limitations(
            evidence=diagnosis.get("evidence", []),
            source_context=diagnosis.get("source_context") or {},
            baseline_quality=baseline_quality_summary,
            dependency_graph=diagnosis["dependency_graph"],
            incident_status="insufficient_baseline",
            has_candidates=False,
        )

    diagnosis["dependency_graph"] = dependency_analyzer.get_graph_details()

    # -------------------------------------
    # 9. GENERATE AI EXPLANATION
    # -------------------------------------

    explanation_engine = ExplanationEngine()
    explanation_result = explanation_engine.explain(diagnosis)
    diagnosis["ai_explanation"] = explanation_result

    return diagnosis
