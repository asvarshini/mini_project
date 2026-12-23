"""Focused tests for RootIQ diagnostic, persistence and API enhancements.

Run from the repository root:
    platform_backend/.venv/Scripts/python.exe -m unittest tests.test_rootiq_enhancements -v
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "platform_backend"))
sys.path.insert(0, str(ROOT / "preprocessing"))
sys.path.insert(0, str(ROOT / "anomaly_detection"))
sys.path.insert(0, str(ROOT / "dependency_analysis"))

os.environ.pop("GEMINI_API_KEY", None)

from preprocessing.preprocessor import (  # noqa: E402
    validate_telemetry, aggregate_metrics, extract_features, correlate_traces,
)
from anomaly_detection.isolation_forest import AnomalyDetector  # noqa: E402
from dependency_analysis.dependency_graph import DependencyAnalyzer  # noqa: E402
from rca_engine.temporal_analysis import TemporalAnalyzer  # noqa: E402
from rca_engine.root_cause_ranker import RootCauseRanker  # noqa: E402
from rca_engine.failure_propagation import FailurePropagationAnalyzer  # noqa: E402
from rca_engine.recommendation_engine import RecommendationEngine  # noqa: E402
from explanation_engine.explanation_engine import ExplanationEngine  # noqa: E402
from rca_engine.rca_pipeline import run_rca  # noqa: E402
import networkx as nx  # noqa: E402


def feature_frame(rows, service="backend", metric="latency", start_minute=0):
    records = []
    base = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    for i, value in enumerate(rows):
        ts = base + timedelta(minutes=start_minute + i)
        records.append({
            "application_id": "test-app",
            "service": service,
            "signal_type": "metric",
            "name": metric,
            "timestamp": ts.isoformat().replace("+00:00", "Z"),
            "value": float(value),
            "unit": "seconds",
        })
    df = aggregate_metrics(validate_telemetry(records))
    return extract_features(df), records


class PreprocessingTests(unittest.TestCase):
    def test_timestamp_normalization_and_validation(self):
        df = validate_telemetry([{
            "application_id": "app", "service": "svc", "signal_type": "metric",
            "name": "latency", "timestamp": "2026-12-01T10:00:00+02:00", "value": "1.5",
        }])
        self.assertEqual(str(df.loc[0, "timestamp"].tz), "UTC")
        self.assertEqual(df.loc[0, "timestamp"].hour, 8)
        self.assertEqual(df.loc[0, "value"], 1.5)

    def test_invalid_timestamp_and_missing_fields_rejected(self):
        with self.assertRaises(ValueError):
            validate_telemetry([{
                "application_id": "app", "service": "svc", "signal_type": "metric",
                "name": "latency", "timestamp": "not-a-date", "value": 1,
            }])
        with self.assertRaises(ValueError):
            validate_telemetry([{"application_id": "app", "service": "svc"}])

    def test_feature_extraction_and_trace_correlation(self):
        features, records = feature_frame([0.4] * 6)
        self.assertEqual(len(features), 6)
        self.assertIn("mean", features.columns)
        records[0]["trace_id"] = "t1"
        records[1]["trace_id"] = "t1"
        traces = correlate_traces(records)
        self.assertEqual(len(traces["t1"]), 2)


class AnomalyTests(unittest.TestCase):
    def test_baseline_quality_states(self):
        detector = AnomalyDetector(min_baseline_samples=5)
        small, _ = feature_frame([0.4, 0.5, 0.45])
        self.assertEqual(detector.assess_baseline_quality(small)["status"], "inadequate")
        large, _ = feature_frame([0.4 + (i % 3) * 0.02 for i in range(40)])
        self.assertEqual(detector.assess_baseline_quality(large)["status"], "adequate")

    def test_too_small_baseline_rejected_and_spike_detected(self):
        detector = AnomalyDetector(min_baseline_samples=5)
        small, _ = feature_frame([0.4, 0.5, 0.45])
        with self.assertRaises(ValueError):
            detector.fit(small)

        baseline, _ = feature_frame([0.4 + (i % 4) * 0.02 for i in range(60)])
        detector = AnomalyDetector(contamination=0.1, min_baseline_samples=5)
        detector.fit(baseline)
        _, incident = feature_frame([0.41, 0.39, 6.5], start_minute=100)
        incoming_df = aggregate_metrics(validate_telemetry(incident))
        incoming = extract_features(incoming_df)
        results = detector.predict(incoming)
        self.assertTrue(bool(results.iloc[-1]["is_anomaly"]))
        for column in ("anomaly_severity", "severity_score", "robust_z", "baseline_median"):
            self.assertIn(column, results.columns)
        self.assertGreater(results.iloc[-1]["robust_z"], 3)


class DependencyTests(unittest.TestCase):
    def test_span_direction_used_not_timestamp_order(self):
        records = [
            {
                "service": "backend", "timestamp": "2026-12-01T10:01:00Z",
                "trace_id": "t1", "span_id": "s1", "parent_span_id": None,
            },
            {
                "service": "database", "timestamp": "2026-12-01T10:00:00Z",
                "trace_id": "t1", "span_id": "s2", "parent_span_id": "s1",
            },
        ]
        analyzer = DependencyAnalyzer()
        graph = analyzer.build_graph(records)
        self.assertTrue(graph.has_edge("backend", "database"))
        self.assertFalse(graph.has_edge("database", "backend"))
        details = analyzer.get_graph_details()
        edge = details["dependencies"][0]
        self.assertTrue(edge["observed"])
        self.assertIn("observed_span", edge["evidence_types"])

    def test_no_timestamp_inference_by_default(self):
        records = [
            {"service": "a", "timestamp": "2026-12-01T10:00:00Z", "trace_id": "t1"},
            {"service": "b", "timestamp": "2026-12-01T10:01:00Z", "trace_id": "t1"},
        ]
        analyzer = DependencyAnalyzer()
        graph = analyzer.build_graph(records)
        self.assertEqual(graph.number_of_edges(), 0)
        self.assertTrue(analyzer.get_graph_details()["incomplete"])

    def test_declared_and_observed_kept_separate(self):
        records = [
            {"service": "backend", "timestamp": "2026-12-01T10:00:00Z",
             "trace_id": "t1", "span_id": "s1", "parent_span_id": None,
             "attributes": {"depends_on": ["cache"]}},
            {"service": "database", "timestamp": "2026-12-01T10:00:01Z",
             "trace_id": "t1", "span_id": "s2", "parent_span_id": "s1"},
        ]
        analyzer = DependencyAnalyzer()
        analyzer.build_graph(records)
        details = analyzer.get_graph_details()
        kinds = {tuple(sorted(e["evidence_types"])): e for e in details["dependencies"]}
        self.assertIn(("declared_dependency",), kinds)
        self.assertIn(("observed_span",), kinds)


class TemporalAndPropagationTests(unittest.TestCase):
    def setUp(self):
        self.evidence = [
            {"evidence_type": "failure_event", "service": "database", "name": "db_timeout",
             "status": "timeout", "timestamp": "2026-12-01T10:00:00Z"},
            {"evidence_type": "anomaly", "service": "database", "metric": "query_time",
             "anomaly_score": -0.4, "timestamp": "2026-12-01T10:00:00Z"},
            {"evidence_type": "anomaly", "service": "backend", "metric": "latency",
             "anomaly_score": -0.35, "timestamp": "2026-12-01T10:01:00Z"},
            {"evidence_type": "anomaly", "service": "backend", "metric": "latency",
             "anomaly_score": -0.33, "timestamp": "2026-12-01T10:02:00Z"},
        ]
        self.graph = nx.DiGraph()
        self.graph.add_edge("backend", "database", evidence_types={"declared_dependency"})

    def test_temporal_order_and_deltas(self):
        result = TemporalAnalyzer().analyze(self.evidence)
        self.assertEqual(result["first_abnormal"], "2026-12-01T10:00:00+00:00")
        self.assertEqual(result["first_failure"], "2026-12-01T10:00:00+00:00")
        self.assertTrue(result["onset_deltas"])
        self.assertEqual(result["onset_deltas"][0]["earlier_service"], "database")

    def test_propagation_marks_inferred_link(self):
        result = FailurePropagationAnalyzer().analyze(self.evidence, self.graph)
        self.assertEqual(result["earliest_supported_service"], "database")
        stages = result["sequence"]
        backend = next(s for s in stages if s["service"] == "backend")
        self.assertEqual(backend["evidence_kind"], "inferred")
        self.assertEqual(backend["dependency_path"], ["database", "backend"])
        self.assertIn("declared_dependency", backend["link_kind"])

    def test_direct_evidence_without_dependency_path(self):
        evidence = self.evidence + [
            {"evidence_type": "anomaly", "service": "cache", "metric": "hit_rate",
             "anomaly_score": -0.4, "timestamp": "2026-12-01T10:03:00Z"},
        ]
        result = FailurePropagationAnalyzer().analyze(evidence, self.graph)
        cache = next(s for s in result["sequence"] if s["service"] == "cache")
        self.assertEqual(cache["evidence_kind"], "direct")
        self.assertIsNone(cache["dependency_path"])


class RankingTests(unittest.TestCase):
    def test_failure_service_ranks_above_later_anomaly(self):
        evidence = [
            {"evidence_type": "failure_event", "service": "database", "name": "db_timeout",
             "status": "timeout", "timestamp": "2026-12-01T10:00:00Z", "trace_id": "t1"},
            {"evidence_type": "anomaly", "service": "backend", "metric": "latency",
             "anomaly_score": -0.5, "severity_score": 0.8,
             "timestamp": "2026-12-01T10:01:00Z", "trace_id": "t1"},
            {"evidence_type": "anomaly", "service": "backend", "metric": "latency",
             "anomaly_score": -0.45, "severity_score": 0.75,
             "timestamp": "2026-12-01T10:02:00Z", "trace_id": "t1"},
        ]
        graph = nx.DiGraph()
        graph.add_edge("backend", "database")
        ranker = RootCauseRanker()
        results = ranker.rank(evidence, graph)
        self.assertEqual(results[0]["service"], "database")
        self.assertIn("supporting_evidence", results[0])
        self.assertIn("contradictory_evidence", results[0])
        self.assertIn("component_scores", results[0])
        self.assertIn("missing_evidence", results[0])
        self.assertIn("not a probability", results[0]["uncertainty"])
        backend = next(r for r in results if r["service"] == "backend")
        self.assertTrue(backend["contradictory_evidence"])

    def test_insufficient_evidence_and_weak_anomaly_filter(self):
        ranker = RootCauseRanker()
        self.assertEqual(ranker.rank([], nx.DiGraph()), [])
        self.assertEqual(ranker.last_assessment["status"], "insufficient_evidence")

        weak = [{
            "evidence_type": "anomaly", "service": "frontend", "metric": "latency",
            "anomaly_score": -0.01, "severity_score": 0.02,
            "timestamp": "2026-12-01T10:00:00Z",
        }]
        self.assertEqual(ranker.rank(weak, nx.DiGraph()), [])
        self.assertEqual(ranker.last_assessment["status"], "insufficient_evidence")

    def test_custom_weights_are_configurable(self):
        ranker = RootCauseRanker(weights={"failure_event": 0.9})
        self.assertEqual(ranker.weights["failure_event"], 0.9)


class ExplanationAndRecommendationTests(unittest.TestCase):
    def test_recommendation_rule_matches(self):
        recs = RecommendationEngine().generate(
            [{"service": "serpapi", "evidence_type": "failure_event",
              "name": "provider_timeout", "status": "timeout"}],
            [],
        )
        self.assertEqual(recs[0]["related_service"], "serpapi")
        self.assertEqual(recs[0]["priority"], "high")

    def test_fallback_explanation_has_ten_sections(self):
        diagnosis = {
            "incident_status": "evidence_found",
            "summary": "database is top candidate.",
            "affected_services": ["database", "backend"],
            "probable_root_causes": [{
                "rank": 1, "service": "database", "score": 100,
                "explanation": "ranked from failure evidence",
                "supporting_evidence": ["Failure evidence: db_timeout"],
                "missing_evidence": ["No trace ids"],
            }],
            "failure_propagation": {"sequence": [{"service": "database",
                "first_observed_at": "2026-12-01T10:00:00Z", "delta_seconds_from_previous": None,
                "evidence_kind": "direct"}]},
            "timeline": [{"service": "database"}],
            "recommendations": [{"related_service": "database", "priority": "high",
                                 "action": "Check connection pool."}],
        }
        result = ExplanationEngine().explain(diagnosis)
        self.assertTrue(result["fallback"])
        self.assertIn("1. Incident Overview", result["explanation"])
        self.assertIn("2. Detected Problem", result["explanation"])
        self.assertIn("10. Diagnostic Limitations", result["explanation"])
        self.assertIn("structured_report", result)


class PipelineTests(unittest.TestCase):
    def test_small_baseline_returns_insufficient_baseline(self):
        _, baseline = feature_frame([0.4, 0.5], start_minute=0)
        _, incident = feature_frame([5.0, 5.1, 5.2], start_minute=10)
        diagnosis = run_rca(incident, baseline)
        self.assertEqual(diagnosis["incident_status"], "insufficient_baseline")
        self.assertEqual(diagnosis["probable_root_causes"], [])
        self.assertEqual(diagnosis["pipeline_metadata"]["baseline_quality"]["status"], "inadequate")


class BackendApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import main as main_module
        from app.services import database

        cls.database = database
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.original_db = database.DATABASE_PATH
        database.DATABASE_PATH = Path(cls.tmp.name) / "test_rootiq.db"
        database.initialize_database()
        from fastapi.testclient import TestClient
        cls.client = TestClient(main_module.app)

    @classmethod
    def tearDownClass(cls):
        import gc
        cls.client.close()
        cls.database.DATABASE_PATH = cls.original_db
        gc.collect()
        cls.tmp.cleanup()

    def _record(self, service, metric, value, minute, dataset_signal="metric", **extra):
        base = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
        record = {
            "application_id": "api-test-app",
            "service": service,
            "signal_type": dataset_signal,
            "name": metric,
            "timestamp": (base + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z"),
            "value": value,
            "unit": "seconds",
        }
        record.update(extra)
        return record

    def test_end_to_end_api_persistence_and_simulation(self):
        client = self.client
        r = client.post("/api/v1/applications", json={"application_id": "api-test-app", "name": "API Test"})
        self.assertIn(r.status_code, (200, 409))

        baseline = []
        for i in range(12):
            baseline.append(self._record("backend", "latency", 0.4 + (i % 3) * 0.02, i,
                trace_id=f"tr-{i}", span_id=f"sb-{i}", parent_span_id=f"sf-{i}",
                attributes={"depends_on": ["database"]}))
            baseline.append(self._record("database", "query_time", 0.08 + (i % 2) * 0.01, i,
                trace_id=f"tr-{i}", span_id=f"sd-{i}", parent_span_id=f"sb-{i}"))
        for rec in baseline:
            r = client.post("/api/v1/telemetry?dataset_type=baseline", json=rec)
            self.assertEqual(r.status_code, 200)
        duplicate = client.post("/api/v1/telemetry?dataset_type=baseline", json=baseline[0])
        self.assertEqual(duplicate.status_code, 200)
        self.assertTrue(duplicate.json()["duplicate"])

        incident = [
            self._record("database", "query_time", 0, 20, dataset_signal="event",
                         name="database_query_timeout", message="timeout",
                         trace_id="itr-20", span_id="ids-20", parent_span_id="ib-20",
                         attributes={"status": "timeout"}),
        ]
        for i in range(20, 25):
            incident.append(self._record("backend", "latency", 4.5 + i * 0.1, i,
                trace_id=f"itr-{i}", span_id=f"ib-{i}", parent_span_id=f"if-{i}",
                attributes={"depends_on": ["database"]}))
            incident.append(self._record("database", "query_time", 0.09, i,
                trace_id=f"itr-{i}", span_id=f"ids-{i}", parent_span_id=f"ib-{i}"))
        for rec in incident:
            r = client.post("/api/v1/telemetry?dataset_type=incident", json=rec)
            self.assertEqual(r.status_code, 200)

        r = client.post("/api/v1/rca/api-test-app/analyze")
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertIn("run_id", body)
        self.assertIn("incident_id", body)
        diagnosis = body["diagnosis"]
        self.assertIn("failure_propagation", diagnosis)
        self.assertIn("temporal_analysis", diagnosis)
        self.assertIn("dependency_graph", diagnosis)
        self.assertEqual(diagnosis["probable_root_causes"][0]["service"], "database")

        latest = client.get("/api/v1/rca/api-test-app/latest")
        self.assertEqual(latest.status_code, 200)
        self.assertEqual(latest.json()["run"]["run_id"], body["run_id"])
        history = client.get("/api/v1/rca/api-test-app/history?limit=5")
        self.assertGreaterEqual(history.json()["total"], 1)

        incident_id = body["incident_id"]
        detail = client.get(f"/api/v1/incidents/{incident_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["probable_root_cause"], "database")
        patch = client.patch(f"/api/v1/incidents/{incident_id}/status",
                             json={"status": "investigating", "note": "looking"})
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.json()["status"], "investigating")
        self.assertEqual(patch.status_code, 200)
        feedback = client.post(f"/api/v1/incidents/{incident_id}/feedback",
                               json={"useful": True, "rating": 5})
        self.assertEqual(feedback.status_code, 200)
        self.assertEqual(len(feedback.json()["feedback"]), 1)

        topology = client.get("/api/v1/services/api-test-app/topology")
        self.assertEqual(topology.status_code, 200)
        topo = topology.json()
        self.assertTrue(any(d["source"] == "backend" and d["target"] == "database"
                            for d in topo["dependencies"]))
        observed = [d for d in topo["dependencies"]
                    if d["source"] == "backend" and d["target"] == "database"][0]
        self.assertTrue(observed["observed"])
        health = client.get("/api/v1/services/api-test-app/health")
        self.assertEqual(health.status_code, 200)

        sim1 = client.post("/api/v1/simulation/run",
                           json={"scenario": "high_cpu", "intensity": 1.3,
                                 "duration_minutes": 15, "seed": 11})
        self.assertEqual(sim1.status_code, 200, sim1.text)
        s1 = sim1.json()
        self.assertTrue(s1["top1_correct"])
        self.assertEqual(s1["expected_root_cause"], "backend")
        sim2 = client.post("/api/v1/simulation/run",
                           json={"scenario": "high_cpu", "intensity": 1.3,
                                 "duration_minutes": 15, "seed": 11})
        self.assertEqual(sim2.json()["predicted_root_cause"], s1["predicted_root_cause"])


if __name__ == "__main__":
    unittest.main()
