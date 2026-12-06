
import sys
from pathlib import Path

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
    extract_features
)
from anomaly_detection.isolation_forest import AnomalyDetector
from dependency_analysis.dependency_graph import DependencyAnalyzer
from rca_engine.diagnosis import RCADiagnosis
from explanation_engine.explanation_engine import ExplanationEngine
# -----------------------------------------
# MAIN RCA PIPELINE
# -----------------------------------------

def run_rca(telemetry_records, normal_baseline_records=None):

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

    normal_metrics = normal_df[
        normal_df["signal_type"] == "metric"
    ].copy()

    incoming_metrics = incoming_df[
        incoming_df["signal_type"] == "metric"
    ].copy()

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

    detector = AnomalyDetector(min_baseline_samples=5)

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

    diagnosis = rca.run(
        telemetry_records=telemetry_records,
        anomaly_results=anomaly_results,
        dependency_graph=graph
    )

    # -------------------------------------
    # 8. ADD PIPELINE METADATA
    # -------------------------------------

    application_id = next(
        (
            record.get("application_id")
            for record in telemetry_records
            if record.get("application_id")
        ),
        None
    )

    diagnosis["application_id"] = application_id

    baseline_feature_rows = len(normal_features)

    baseline_quality = {
        "status": (
            "adequate"
            if baseline_feature_rows >= 20
            else "limited"
        ),
        "feature_rows": baseline_feature_rows,
        "recommended_minimum": 20,
        "message": (
            "Baseline contains sufficient feature rows."
            if baseline_feature_rows >= 20
            else
            "Baseline is small. Anomaly results are preliminary. "
            "Collect more normal telemetry to improve reliability."
        )
    }

    diagnosis["pipeline_metadata"] = {
        "input_records": len(telemetry_records),
        "baseline_records": len(normal_baseline_records),
        "normal_feature_rows": baseline_feature_rows,
        "incoming_feature_rows": len(incoming_features),
        "detected_anomalies": int(
            anomaly_results["is_anomaly"].sum()
        ),
        "dependency_services": graph.number_of_nodes(),
        "dependency_relationships": graph.number_of_edges(),
        "baseline_quality": baseline_quality
    }

    # -------------------------------------
    # 9. GENERATE AI EXPLANATION
    # -------------------------------------

    explanation_engine = ExplanationEngine()

    explanation_result = explanation_engine.explain(diagnosis)
    diagnosis["dependency_graph"] = dependency_analyzer.get_graph_details()
    diagnosis["ai_explanation"] = explanation_result

    return diagnosis

