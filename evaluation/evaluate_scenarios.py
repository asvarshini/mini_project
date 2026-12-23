"""Independent scenario evaluation for RootIQ.

Uses the simulator telemetry generator to build controlled scenarios and
compares the RCA engine outputs against separately stored ground truth.
Ground truth is never passed into the diagnostic engine as an input feature.

Measured metrics:
- Root-cause Top-1 and Top-3 accuracy
- Anomaly detection precision, recall, F1 and false-positive rate
- Incident detection time (first true-positive observation after fault onset)
- Detector prediction latency in milliseconds

Run from the repository root:
    platform_backend/.venv/Scripts/python.exe evaluation/evaluate_scenarios.py
"""

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import pandas as pd
from sklearn.metrics import confusion_matrix, precision_score, recall_score

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "platform_backend"))
sys.path.insert(0, str(ROOT / "preprocessing"))
sys.path.insert(0, str(ROOT / "anomaly_detection"))

from app.routes.simulation import SCENARIOS, _generate_telemetry  # noqa: E402
from anomaly_detection.isolation_forest import AnomalyDetector  # noqa: E402
from preprocessing.preprocessor import (  # noqa: E402
    aggregate_metrics,
    extract_features,
    validate_telemetry,
)
from rca_engine.rca_pipeline import run_rca  # noqa: E402


def _observation_key(service, name, timestamp):
    return (str(service), str(name), pd.Timestamp(timestamp).floor("min"))


def _anomaly_metrics(baseline, incident, ground_truth):
    """Evaluate anomaly detection on aggregated observations.

    Labels come from a separate list produced by the simulator generator.
    The detector only receives metric values and normal baseline features.
    """
    metric_rows = []
    positive_keys = set()
    for record, is_injected in zip(incident, ground_truth):
        if record.get("signal_type") != "metric":
            continue
        metric_rows.append(record)
        if is_injected:
            positive_keys.add(_observation_key(
                record.get("service"), record.get("name"), record.get("timestamp")
            ))

    baseline_df = validate_telemetry(baseline)
    incident_df = validate_telemetry(metric_rows)
    baseline_features = extract_features(
        aggregate_metrics(baseline_df[baseline_df["signal_type"] == "metric"])
    )
    incident_features = extract_features(
        aggregate_metrics(incident_df[incident_df["signal_type"] == "metric"])
    )

    detector = AnomalyDetector(contamination=0.10, min_baseline_samples=5)
    detector.fit(baseline_features)

    start = time.perf_counter()
    predictions = detector.predict(incident_features)
    latent_ms = round((time.perf_counter() - start) * 1000, 3)

    y_true = []
    y_pred = []
    observation_times = []
    for _, row in predictions.iterrows():
        key = _observation_key(row.get("service"), row.get("name"), row.get("timestamp"))
        y_true.append(1 if key in positive_keys else 0)
        y_pred.append(1 if bool(row.get("is_anomaly")) else 0)
        observation_times.append(pd.Timestamp(row.get("timestamp")))

    tp = fp = fn = tn = 0
    if y_true:
        tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    precision = precision_score(y_true, y_pred, zero_division=0) if y_true else 0.0
    recall = recall_score(y_true, y_pred, zero_division=0) if y_true else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if (precision + recall) > 0 else 0.0
    )
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

    positive_times = sorted(
        pd.Timestamp(key[2]) for key in positive_keys
    )
    true_positive_times = [
        observation_times[index]
        for index in range(len(y_true))
        if y_true[index] == 1 and y_pred[index] == 1
    ]
    detection_time_seconds = None
    if positive_times and true_positive_times:
        first_true_positive = min(true_positive_times)
        detection_time_seconds = round(
            max(0.0, (first_true_positive - positive_times[0]).total_seconds()),
            1,
        )

    return {
        "anomaly_true_positives": int(tp),
        "anomaly_false_positives": int(fp),
        "anomaly_false_negatives": int(fn),
        "anomaly_true_negatives": int(tn),
        "anomaly_precision": round(float(precision), 4),
        "anomaly_recall": round(float(recall), 4),
        "anomaly_f1": round(float(f1), 4),
        "false_positive_rate": round(float(fpr), 4),
        "positive_observations": int(sum(y_true)),
        "scored_observations": len(y_true),
        "detection_time_seconds": detection_time_seconds,
        "detector_latency_ms": latent_ms,
    }


def evaluate(seeds=(1, 7, 13), intensity=1.2, duration_minutes=15):
    results = []
    seeds = list(seeds)

    for seed in seeds:
        for scenario in SCENARIOS:
            spec = SCENARIOS[scenario]
            app_id = f"eval-{scenario}-{seed}"
            records, _, ground_truth = _generate_telemetry(
                scenario, intensity, duration_minutes, seed, app_id,
                return_ground_truth=True,
            )
            baseline = [r for r in records if r["timestamp"] < "2026-12-10T09:40:00Z"]
            incident = [r for r in records if r["timestamp"] >= "2026-12-10T09:40:00Z"]
            incident_truth = [
                label for record, label in zip(records, ground_truth)
                if record["timestamp"] >= "2026-12-10T09:40:00Z"
            ]

            diagnosis = run_rca(incident, baseline)
            candidates = [c["service"] for c in diagnosis.get("probable_root_causes", [])]
            expected = spec["expected_root_cause"]
            anomaly = _anomaly_metrics(baseline, incident, incident_truth)
            results.append({
                "scenario": scenario,
                "seed": seed,
                "expected": expected,
                "ranked": candidates[:3],
                "top1": bool(candidates and candidates[0] == expected),
                "top3": expected in candidates[:3],
                "incident_status": diagnosis.get("incident_status"),
                "detected_anomalies": diagnosis["pipeline_metadata"]["detected_anomalies"],
                "evidence_items": diagnosis.get("evidence_count", 0),
                **anomaly,
            })

    return results


def _aggregate_anomaly(results):
    tp = sum(r["anomaly_true_positives"] for r in results)
    fp = sum(r["anomaly_false_positives"] for r in results)
    fn = sum(r["anomaly_false_negatives"] for r in results)
    tn = sum(r["anomaly_true_negatives"] for r in results)
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    detection_times = [
        r["detection_time_seconds"] for r in results
        if r["detection_time_seconds"] is not None
    ]
    latencies = [r["detector_latency_ms"] for r in results]
    return {
        "anomaly_true_positives": int(tp),
        "anomaly_false_positives": int(fp),
        "anomaly_false_negatives": int(fn),
        "anomaly_true_negatives": int(tn),
        "anomaly_precision": round(precision, 4),
        "anomaly_recall": round(recall, 4),
        "anomaly_f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "detection_time_mean_seconds": (
            round(sum(detection_times) / len(detection_times), 1)
            if detection_times else None
        ),
        "detection_time_min_seconds": min(detection_times) if detection_times else None,
        "detection_time_max_seconds": max(detection_times) if detection_times else None,
        "detection_time_runs": len(detection_times),
        "detector_latency_mean_ms": round(sum(latencies) / len(latencies), 3) if latencies else None,
    }


def main():
    seeds = (1, 7, 13)
    results = evaluate(seeds=seeds)
    total = len(results)
    top1 = sum(r["top1"] for r in results)
    top3 = sum(r["top3"] for r in results)
    aggregate = _aggregate_anomaly(results)

    by_scenario = defaultdict(lambda: {
        "n": 0, "top1": 0, "top3": 0,
        "anomaly_tp": 0, "anomaly_fp": 0, "anomaly_fn": 0, "anomaly_tn": 0,
        "detection_times": [],
    })
    for r in results:
        bucket = by_scenario[r["scenario"]]
        bucket["n"] += 1
        bucket["top1"] += int(r["top1"])
        bucket["top3"] += int(r["top3"])
        bucket["anomaly_tp"] += r["anomaly_true_positives"]
        bucket["anomaly_fp"] += r["anomaly_false_positives"]
        bucket["anomaly_fn"] += r["anomaly_false_negatives"]
        bucket["anomaly_tn"] += r["anomaly_true_negatives"]
        if r["detection_time_seconds"] is not None:
            bucket["detection_times"].append(r["detection_time_seconds"])

    scenario_summary = {}
    for name, bucket in by_scenario.items():
        tp, fp, fn, tn = bucket["anomaly_tp"], bucket["anomaly_fp"], bucket["anomaly_fn"], bucket["anomaly_tn"]
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        fpr = fp / (fp + tn) if (fp + tn) else 0.0
        times = bucket["detection_times"]
        scenario_summary[name] = {
            "runs": bucket["n"],
            "top1_accuracy": round(bucket["top1"] / bucket["n"], 4),
            "top3_accuracy": round(bucket["top3"] / bucket["n"], 4),
            "anomaly_precision": round(precision, 4),
            "anomaly_recall": round(recall, 4),
            "anomaly_f1": round(f1, 4),
            "false_positive_rate": round(fpr, 4),
            "detection_time_mean_seconds": round(sum(times) / len(times), 1) if times else None,
        }

    print("RootIQ independent scenario evaluation")
    print("======================================")
    print(f"Scenarios: {len(SCENARIOS)}  Seeds: {list(seeds)}  Total runs: {total}")
    print(f"Settings: intensity=1.2, duration_minutes=15")
    print(f"Top-1 accuracy: {top1}/{total} = {top1 / total:.1%}")
    print(f"Top-3 accuracy: {top3}/{total} = {top3 / total:.1%}")
    print(f"Anomaly precision: {aggregate['anomaly_precision']:.1%}")
    print(f"Anomaly recall: {aggregate['anomaly_recall']:.1%}")
    print(f"Anomaly F1: {aggregate['anomaly_f1']:.1%}")
    print(f"False-positive rate: {aggregate['false_positive_rate']:.1%}")
    print(f"Mean detection time: {aggregate['detection_time_mean_seconds']} s")
    print(f"Mean detector latency: {aggregate['detector_latency_mean_ms']} ms")
    print("\nPer scenario:")
    for name, bucket in by_scenario.items():
        summary = scenario_summary[name]
        print(
            f"- {name}: top1 {bucket['top1']}/{bucket['n']}, top3 {bucket['top3']}/{bucket['n']}, "
            f"precision {summary['anomaly_precision']:.2f}, recall {summary['anomaly_recall']:.2f}, "
            f"FPR {summary['false_positive_rate']:.2f}, "
            f"detection {summary['detection_time_mean_seconds']} s"
        )
    print("\nDetails:")
    for r in results:
        mark = "OK" if r["top1"] else "MISS"
        print(
            f"[{mark}] {r['scenario']} seed={r['seed']} expected={r['expected']} "
            f"ranked={r['ranked']} detection={r['detection_time_seconds']}s"
        )

    output = {
        "settings": {"seeds": list(seeds), "intensity": 1.2, "duration_minutes": 15},
        "total_runs": total,
        "top1_accuracy": round(top1 / total, 4),
        "top3_accuracy": round(top3 / total, 4),
        **aggregate,
        "per_scenario": scenario_summary,
        "results": results,
        "limitations": [
            "Small synthetic sample (18 runs, 6 scenarios, 3 seeds).",
            "Simulator generator and ranking logic were developed together; "
            "this is a controlled regression check, not independent real-incident accuracy.",
            "Expected cause and anomaly labels come from scenario ground truth and are never given to the engine.",
            "Detection time measures the first true-positive observation after injected fault onset in the synthetic window.",
        ],
    }
    out_path = Path(__file__).resolve().parent / "scenario_evaluation_results.json"
    out_path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"\nSaved results to {out_path}")


if __name__ == "__main__":
    main()
