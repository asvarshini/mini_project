"""Tests for actionable diagnosis, source context, rules and verification.

Run from the repository root:
    platform_backend/.venv/Scripts/python.exe -m unittest tests.test_actionable_diagnosis -v
"""

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "platform_backend"))
sys.path.insert(0, str(ROOT / "preprocessing"))
sys.path.insert(0, str(ROOT / "anomaly_detection"))
sys.path.insert(0, str(ROOT / "dependency_analysis"))

os.environ.pop("GEMINI_API_KEY", None)

from preprocessing.preprocessor import validate_telemetry, aggregate_metrics, extract_features  # noqa: E402
from rca_engine.diagnosis import RCADiagnosis  # noqa: E402
from rca_engine.evidence_collector import EvidenceCollector  # noqa: E402
from rca_engine.recommendation_engine import RecommendationEngine  # noqa: E402
from rca_engine.root_cause_ranker import RootCauseRanker  # noqa: E402
from rca_engine.verification import compare_with_previous  # noqa: E402
from rca_engine.rca_pipeline import run_rca  # noqa: E402
from rca_engine.diagnostic_rules import SOURCE_LOCATION_UNAVAILABLE  # noqa: E402
from rca_engine.actionable_diagnosis import build_detected_problems  # noqa: E402
from explanation_engine.explanation_engine import ExplanationEngine  # noqa: E402
import networkx as nx  # noqa: E402


def make_record(service, name, value, minute, signal_type="metric", **extra):
    base = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    record = {
        "application_id": "test-app",
        "service": service,
        "signal_type": signal_type,
        "name": name,
        "timestamp": (base + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z"),
        "value": value,
        "unit": "seconds",
        "attributes": {},
    }
    record.update(extra)
    return record


def feature_frame(rows, service="backend", metric="latency", start_minute=0):
    records = []
    for i, value in enumerate(rows):
        records.append(make_record(
            service, metric, float(value), start_minute + i,
        ))
    df = aggregate_metrics(validate_telemetry(records))
    return extract_features(df), records


class EvidenceCollectorTests(unittest.TestCase):
    def test_nested_attributes_status_and_source_fields_are_preserved(self):
        records = [
            make_record(
                "api_client", "fetch_hotel_data", 0, 5, signal_type="event",
                message="Provider request timed out",
                attributes={
                    "status": "timeout",
                    "operation": "hotel_search",
                    "endpoint": "/hotels/search",
                    "file": "services/api_client.py",
                    "function": "fetch_hotel_data",
                    "line": 84,
                    "exception_type": "TimeoutError",
                    "error_code": "ETIMEDOUT",
                    "http_status": 504,
                    "stack_trace": "TimeoutError: provider timeout\n  at fetch_hotel_data (api_client.py:84)",
                    "timeout_seconds": 5,
                },
            ),
            make_record(
                "backend", "api_response_time", 0.4, 5,
                attributes={"status": "success"},
            ),
        ]
        evidence = EvidenceCollector().collect(records, None)
        self.assertEqual(len(evidence), 1)
        item = evidence[0]
        self.assertEqual(item["evidence_type"], "failure_event")
        self.assertEqual(item["status"], "timeout")
        self.assertEqual(item["operation"], "hotel_search")
        self.assertEqual(item["endpoint"], "/hotels/search")
        self.assertEqual(item["file_path"], "services/api_client.py")
        self.assertEqual(item["function_name"], "fetch_hotel_data")
        self.assertEqual(item["line_number"], 84)
        self.assertEqual(item["exception_type"], "TimeoutError")
        self.assertEqual(item["error_code"], "ETIMEDOUT")
        self.assertEqual(item["http_status"], 504)
        self.assertIn("TimeoutError", item["stack_trace"])
        self.assertTrue(item["evidence_id"].startswith("ev-"))
        self.assertTrue(item["source_location_available"])
        self.assertTrue(item["diagnostic_context"]["has_source_location"])

    def test_healthy_records_do_not_become_failure_evidence(self):
        records = [
            make_record("backend", "latency", 0.4, 0, attributes={"status": "success"}),
            make_record("backend", "request_completed", 1, 1, signal_type="event",
                        attributes={"status": "success"}),
        ]
        self.assertEqual(EvidenceCollector().collect(records, None), [])

    def test_duplicate_failure_records_are_deduplicated(self):
        record = make_record("database", "database_query_timeout", 0, 5,
                             signal_type="event", attributes={"status": "timeout"})
        evidence = EvidenceCollector().collect([record, dict(record)], None)
        self.assertEqual(len(evidence), 1)


class RecommendationRuleTests(unittest.TestCase):
    def _match(self, **evidence):
        evidence.setdefault("service", "svc")
        evidence.setdefault("evidence_type", "failure_event")
        evidence.setdefault("timestamp", "2026-12-01T10:00:00Z")
        evidence["evidence_id"] = evidence.get("evidence_id", "ev-test")
        recs = RecommendationEngine().generate([evidence], [], context={})
        return recs

    def test_categories_produce_complete_actionable_recommendations(self):
        cases = [
            ({"name": "request_failed", "message": "HTTP 401 unauthorized", "http_status": 401}, "api_auth_failure"),
            ({"name": "rate_limit_exceeded", "message": "HTTP 429 too many requests"}, "quota_or_rate_limit"),
            ({"name": "connection_refused", "message": "database connection pool exhausted"}, "database_connection_failure"),
            ({"name": "database_query_timeout", "status": "timeout"}, "database_query_timeout"),
            ({"name": "network_error", "message": "DNS name resolution failed", "status": "error"}, "network_connectivity"),
            ({"name": "schema_validation_failed", "message": "invalid input 422", "status": "error"}, "invalid_input_or_schema"),
            ({"name": "provider_timeout", "message": "external provider timeout", "status": "timeout"}, "external_api_timeout"),
        ]
        for evidence, expected_rule in cases:
            with self.subTest(rule=expected_rule):
                recs = self._match(**evidence)
                self.assertTrue(recs, recs)
                rec = next((item for item in recs if item["rule_id"] == expected_rule), None)
                self.assertIsNotNone(rec, [item["rule_id"] for item in recs])
                for field in (
                    "related_service", "related_operation", "problem_description",
                    "probable_reason", "supporting_evidence", "recommended_action",
                    "troubleshooting_steps", "priority", "verification_steps",
                    "uncertainty", "confidence", "source_location_note", "evidence_ids",
                ):
                    self.assertIn(field, rec)
                self.assertTrue(rec["troubleshooting_steps"])
                self.assertTrue(rec["verification_steps"])
                self.assertEqual(rec["source_location_note"], SOURCE_LOCATION_UNAVAILABLE)
                self.assertIsNone(rec["source_location"])
                self.assertEqual(rec["evidence_ids"], ["ev-test"])

    def test_repeated_exceptions_and_resource_exhaustion_rules(self):
        import pandas as pd

        records = [
            make_record("backend", "handler", 0, 1, signal_type="log",
                        message="Unhandled exception in handler", exception_type="ValueError",
                        attributes={"status": "error"}),
            make_record("backend", "handler", 0, 2, signal_type="log",
                        message="Unhandled exception in handler", exception_type="ValueError",
                        attributes={"status": "error"}),
        ]
        anomaly_frame = pd.DataFrame([{
            "service": "backend", "name": "cpu_usage", "timestamp": "2026-12-01T10:03:00Z",
            "is_anomaly": True, "anomaly_score": -0.4, "anomaly_severity": "high",
            "severity_score": 0.7, "robust_z": 8.0, "baseline_median": 30.0,
            "baseline_mad": 3.0, "detection_explanation": "Deviation above baseline",
            "mean": 99.0, "count": 1,
        }])
        evidence = EvidenceCollector().collect(records, anomaly_frame)
        recs = RecommendationEngine().generate(evidence, [], context={})
        ids = {item["rule_id"] for item in recs}
        self.assertIn("repeated_exceptions", ids)
        self.assertIn("resource_exhaustion", ids)
        repeated = next(item for item in recs if item["rule_id"] == "repeated_exceptions")
        self.assertGreaterEqual(len(repeated["evidence_ids"]), 2)

    def test_unknown_category_uses_generic_rule_without_fabricating_evidence(self):
        item = {
            "evidence_id": "ev-unknown",
            "evidence_type": "failure_log",
            "service": "mystery_service",
            "name": "unclassified_glitch",
            "message": "unexpected condition",
            "status": "failed",
            "timestamp": "2026-12-01T10:00:00Z",
            "attributes": {},
        }
        cause = {
            "service": "mystery_service", "rank": 1, "score": 80.0,
            "explanation": "mystery_service ranked from failure evidence.",
            "supporting_evidence": ["Failure evidence: unclassified_glitch (failed)"],
        }
        recs = RecommendationEngine().generate([item], [cause], context={})
        self.assertEqual(len(recs), 1)
        rec = recs[0]
        self.assertEqual(rec["rule_id"], "generic_investigation")
        self.assertEqual(rec["category"], "generic_investigation")
        self.assertIsNone(rec["source_location"])
        self.assertEqual(rec["source_location_note"], SOURCE_LOCATION_UNAVAILABLE)
        self.assertIn("unclassified_glitch", " ".join(rec["supporting_evidence"]).lower())
        self.assertNotIn("services/", " ".join(rec["supporting_evidence"]).lower())

    def test_each_problem_field_gets_evidence_cause_and_rectification(self):
        evidence = [
            {
                "evidence_id": "ev-query", "evidence_type": "anomaly",
                "service": "database", "metric": "db_query_duration",
                "timestamp": "2026-12-01T10:00:00Z", "severity_score": 0.8,
                "anomaly_severity": "high",
            },
            {
                "evidence_id": "ev-conn", "evidence_type": "anomaly",
                "service": "database", "metric": "db_connection_usage",
                "timestamp": "2026-12-01T10:00:00Z", "severity_score": 0.9,
                "anomaly_severity": "critical",
            },
            {
                "evidence_id": "ev-api", "evidence_type": "anomaly",
                "service": "backend", "metric": "api_response_time",
                "timestamp": "2026-12-01T10:00:00Z", "severity_score": 0.8,
                "anomaly_severity": "high",
            },
        ]
        recommendations = [
            {
                "recommendation_id": "rec-backend-error-rate",
                "related_service": "backend", "rule_id": "elevated_error_rate",
                "label": "Elevated error rate", "priority": "high",
                "related_operation": "error_rate",
                "probable_reason": "Error rate increased.",
                "recommended_action": "Inspect failed requests.",
                "troubleshooting_steps": ["Check logs."],
                "verification_steps": ["Retry requests."],
                "confidence": "medium",
            },
            {
                "recommendation_id": "rec-database-slow-query",
                "related_service": "database", "rule_id": "database_slow_query",
                "label": "Slow database query", "priority": "high",
                "related_operation": "db_query_duration",
                "probable_reason": "A query is slow.",
                "recommended_action": "Inspect the query plan.",
                "troubleshooting_steps": ["Check indexes."],
                "verification_steps": ["Run the query again."],
                "confidence": "medium",
            },
        ]
        problems = build_detected_problems(evidence, recommendations, [])
        by_key = {(p["service"], p["metric"]): p for p in problems}

        query = by_key[("database", "db_query_duration")]
        self.assertEqual(query["matched_rule_id"], "database_slow_query")
        self.assertIn("query", query["probable_cause"].lower())
        self.assertIn("query", query["recommended_action"].lower())
        self.assertTrue(query["rectification_steps"])
        self.assertTrue(query["verification_steps"])
        self.assertTrue(query["evidence_lines"])

        connection = by_key[("database", "db_connection_usage")]
        self.assertEqual(connection["matched_rule_id"], "database_connection_pressure")
        self.assertIn("connection", connection["probable_cause"].lower())

        # A service-level error-rate recommendation must not replace the
        # latency explanation for a different signal field.
        api = by_key[("backend", "api_response_time")]
        self.assertEqual(api["matched_rule_id"], "high_application_latency")
        self.assertIn("longer than", api["probable_cause"].lower())
        for problem in problems:
            for field in (
                "probable_cause", "why_suspected", "recommended_action",
                "rectification_steps", "verification_steps", "evidence_lines",
                "source_location_note",
            ):
                self.assertIn(field, problem)
            self.assertTrue(problem["probable_cause"])
            self.assertTrue(problem["recommended_action"])
            self.assertIn("Exact source-code location unavailable", problem["source_location_note"])

    def test_rule_with_source_evidence_returns_source_location(self):
        evidence = {
            "evidence_id": "ev-auth",
            "evidence_type": "failure_log",
            "service": "api_client",
            "name": "request_failed",
            "status": "error",
            "http_status": 401,
            "exception_type": "AuthError",
            "file_path": "services/auth.py",
            "function_name": "get_token",
            "line_number": 42,
            "timestamp": "2026-12-01T10:00:00Z",
            "attributes": {},
        }
        recs = RecommendationEngine().generate([evidence], [], context={})
        rec = next(item for item in recs if item["rule_id"] == "api_auth_failure")
        self.assertIsNotNone(rec["source_location"])
        self.assertEqual(rec["source_location"]["file_path"], "services/auth.py")
        self.assertEqual(rec["source_location"]["line_number"], 42)


class RankingBehaviourTests(unittest.TestCase):
    def test_repeated_evidence_is_capped_and_scores_are_not_probabilities(self):
        evidence = [
            {
                "evidence_id": f"ev-fail-{i}",
                "evidence_type": "failure_event",
                "service": "database",
                "name": "database_query_timeout",
                "status": "timeout",
                "timestamp": f"2026-12-01T10:00:0{i % 10}Z",
            }
            for i in range(20)
        ]
        results = RootCauseRanker().rank(evidence, nx.DiGraph())
        self.assertEqual(results[0]["service"], "database")
        self.assertLessEqual(results[0]["component_scores"]["failure_event"], 1.0)
        self.assertEqual(results[0]["score_type"], "relative_heuristic_ranking")
        self.assertFalse(results[0]["is_probability"])
        self.assertIn("not a probability", results[0]["uncertainty"])
        self.assertEqual(len(results[0]["evidence_ids"]), len(set(results[0]["evidence_ids"])))

    def test_trace_correlation_and_dependency_direction_are_reflected(self):
        evidence = [
            {"evidence_id": "e1", "evidence_type": "failure_event", "service": "database",
             "name": "database_query_timeout", "status": "timeout",
             "timestamp": "2026-12-01T10:00:00Z", "trace_id": "trace-1"},
            {"evidence_id": "e2", "evidence_type": "anomaly", "service": "backend",
             "metric": "api_response_time", "anomaly_score": -0.5, "severity_score": 0.8,
             "timestamp": "2026-12-01T10:01:00Z", "trace_id": "trace-1"},
            {"evidence_id": "e3", "evidence_type": "anomaly", "service": "backend",
             "metric": "api_response_time", "anomaly_score": -0.45, "severity_score": 0.7,
             "timestamp": "2026-12-01T10:02:00Z", "trace_id": "trace-1"},
        ]
        graph = nx.DiGraph()
        graph.add_edge("backend", "database")
        results = RootCauseRanker().rank(evidence, graph)
        database = next(item for item in results if item["service"] == "database")
        backend = next(item for item in results if item["service"] == "backend")
        self.assertEqual(database["component_scores"]["dependency_position"], 1.0)
        self.assertGreater(backend["component_scores"]["trace_correlation"], 0.0)
        self.assertTrue(backend["contradictory_evidence"])
        self.assertEqual(results[0]["service"], "database")
        self.assertIn("evidence_ids", database)


class DiagnosisAndExplanationTests(unittest.TestCase):
    def test_no_anomalies_status_and_limitations(self):
        diagnosis = RCADiagnosis().run([], None, nx.DiGraph(), application_id="empty-app")
        self.assertEqual(diagnosis["incident_status"], "no_anomalies_detected")
        self.assertEqual(diagnosis["probable_root_causes"], [])
        self.assertEqual(diagnosis["incident_severity"], "none")
        self.assertTrue(any("No anomaly observations" in item for item in diagnosis["diagnostic_limitations"]))

    def test_missing_source_context_is_explicit_and_not_invented(self):
        evidence = [
            {
                "evidence_id": "ev-1",
                "evidence_type": "failure_event",
                "service": "database",
                "name": "database_query_timeout",
                "status": "timeout",
                "timestamp": "2026-12-01T10:00:00Z",
                "attributes": {"status": "timeout"},
            }
        ]
        recs = RecommendationEngine().generate(evidence, [], context={})
        self.assertTrue(recs)
        for rec in recs:
            self.assertIsNone(rec["source_location"])
            self.assertIn("Exact source-code location unavailable", rec["source_location_note"])
            self.assertNotIn("file_path", rec)

    def test_fallback_explanation_has_requested_sections_and_no_invented_source(self):
        diagnosis = {
            "application_id": "app",
            "incident_status": "evidence_found",
            "incident_severity": "high",
            "severity_basis": "Highest anomaly severity label: high.",
            "summary": "database is top candidate.",
            "problem_detected": "1 anomalous observation and 1 failure evidence item.",
            "affected_services": ["database"],
            "detected_problems": [{
                "service": "database", "metric": None, "problem": "Failure evidence on database",
                "observation_count": 1, "max_severity": "high", "kind": "failure",
            }],
            "evidence_count": 1,
            "evidence": [{"evidence_type": "failure_event", "service": "database",
                          "name": "database_query_timeout", "status": "timeout",
                          "timestamp": "2026-12-01T10:00:00Z"}],
            "evidence_coverage": {"evidence_items": 1, "with_trace_id": 0, "with_source_location": 0},
            "probable_root_causes": [{
                "rank": 1, "service": "database", "score": 100,
                "explanation": "ranked from failure evidence",
                "supporting_evidence": ["Failure evidence: database_query_timeout (timeout)"],
                "missing_evidence": ["No trace ids"],
            }],
            "failure_propagation": {"sequence": []},
            "timeline": [{"service": "database"}],
            "recommendations": [{
                "related_service": "database", "priority": "high",
                "related_operation": "database_query_timeout",
                "problem_description": "Database query timeout",
                "probable_reason": "Query exceeded timeout",
                "recommended_action": "Inspect slow query.",
                "troubleshooting_steps": ["Inspect query plan."],
                "verification_steps": ["Run query again."],
                "uncertainty": "Probable, not confirmed.",
                "source_location": None,
                "source_location_note": SOURCE_LOCATION_UNAVAILABLE,
            }],
            "source_context": {"available": False, "locations": [], "note": SOURCE_LOCATION_UNAVAILABLE},
            "diagnostic_limitations": ["Scores are heuristic.", SOURCE_LOCATION_UNAVAILABLE],
        }
        result = ExplanationEngine().explain(diagnosis)
        self.assertTrue(result["fallback"])
        explanation = result["explanation"]
        for heading in ExplanationEngine.SECTIONS:
            self.assertIn(heading, explanation)
        self.assertIn(SOURCE_LOCATION_UNAVAILABLE, explanation)
        self.assertNotIn("services/", explanation)

    def test_fallback_explanation_includes_problem_cause_and_rectification(self):
        diagnosis = {
            "incident_status": "evidence_found",
            "summary": "database is top candidate.",
            "problem_detected": "1 problem.",
            "affected_services": ["database"],
            "detected_problems": [{
                "service": "database", "metric": "db_query_duration",
                "kind": "anomaly_metric", "problem": "Anomalous metric db_query_duration",
                "observation_count": 3, "max_severity": "high",
                "probable_cause": "A database query is slow.",
                "recommended_action": "Inspect the query plan and add an index.",
                "evidence_lines": ["Anomalous metric db_query_duration on database"],
                "rectification_steps": ["Inspect the query plan."],
                "verification": "Run the query again.",
            }],
        }
        result = ExplanationEngine().explain(diagnosis)
        self.assertTrue(result["fallback"])
        explanation = result["explanation"]
        self.assertIn("Probable cause: A database query is slow.", explanation)
        self.assertIn("How to rectify: Inspect the query plan and add an index.", explanation)
        self.assertIn("1. Inspect the query plan.", explanation)


class VerificationTests(unittest.TestCase):
    def _diagnosis(self, anomalies, evidence=None):
        return {"anomalies": anomalies, "evidence": evidence or []}

    def test_no_previous_run(self):
        result = compare_with_previous(None, self._diagnosis([]), None, [])
        self.assertFalse(result["available"])
        self.assertIn("does not prove", result["note"])

    def test_improved_remains_and_cannot_verify(self):
        previous = {
            "run_id": "run-old",
            "created_at": "2026-12-01T10:00:00Z",
            "diagnosis": self._diagnosis([
                {"service": "backend", "metric": "latency", "anomaly_severity": "high",
                 "severity_score": 0.7, "timestamp": "2026-12-01T10:00:00Z"},
                {"service": "database", "metric": "query_time", "anomaly_severity": "high",
                 "severity_score": 0.8, "timestamp": "2026-12-01T10:00:00Z"},
                {"service": "serpapi", "metric": "hotel_search_duration", "anomaly_severity": "high",
                 "severity_score": 0.8, "timestamp": "2026-12-01T10:00:00Z"},
            ]),
        }
        current = self._diagnosis([
            {"service": "database", "metric": "query_time", "anomaly_severity": "high",
             "severity_score": 0.85, "timestamp": "2026-12-01T11:00:00Z"},
            {"service": "payment", "metric": "payment_latency", "anomaly_severity": "medium",
             "severity_score": 0.5, "timestamp": "2026-12-01T11:00:00Z"},
        ])
        current_records = [
            make_record("backend", "latency", 0.4, 0),
            make_record("database", "query_time", 5.0, 0),
            make_record("payment", "payment_latency", 0.4, 0),
        ]
        result = compare_with_previous(previous, current, None, current_records)
        self.assertTrue(result["available"])
        by_signal = {
            (item["service"], item["metric"]): item for item in result["signals"]
        }
        self.assertEqual(by_signal[("backend", "latency")]["status"], "improved")
        self.assertEqual(by_signal[("database", "query_time")]["status"], "remains_abnormal")
        self.assertEqual(by_signal[("serpapi", "hotel_search_duration")]["status"], "cannot_verify")
        self.assertEqual(result["counts"]["new"], 1)
        self.assertEqual(result["new_signals"][0]["service"], "payment")
        self.assertIn("does not prove", result["note"])

    def test_failure_signal_verification_when_service_has_no_current_telemetry(self):
        previous = {
            "run_id": "run-old",
            "created_at": "2026-12-01T10:00:00Z",
            "diagnosis": self._diagnosis([], [{
                "evidence_type": "failure_event", "service": "database",
                "name": "database_query_timeout", "status": "timeout",
                "timestamp": "2026-12-01T10:00:00Z", "evidence_id": "ev-old",
            }]),
        }
        current = self._diagnosis([])
        result = compare_with_previous(previous, current, None, [])
        self.assertEqual(result["signals"][0]["status"], "cannot_verify")


class PipelineAndApiTests(unittest.TestCase):
    def test_insufficient_baseline_adds_missing_telemetry_recommendation(self):
        _, baseline = feature_frame([0.4, 0.5], start_minute=0)
        _, incident = feature_frame([5.0, 5.1, 5.2], start_minute=10)
        diagnosis = run_rca(incident, baseline)
        self.assertEqual(diagnosis["incident_status"], "insufficient_baseline")
        self.assertEqual(diagnosis["probable_root_causes"], [])
        self.assertTrue(any(
            item.get("rule_id") == "missing_telemetry"
            for item in diagnosis["recommendations"]
        ))
        self.assertTrue(any(
            "Exact source-code location unavailable" in item
            for item in diagnosis["diagnostic_limitations"]
        ))

    def test_too_small_incident_with_no_metric_observations_rejected(self):
        _, baseline = feature_frame([0.4 + (i % 3) * 0.02 for i in range(30)])
        records = [make_record("backend", "failure", None, 50, signal_type="event",
                               message="failure")]
        with self.assertRaises(ValueError):
            run_rca(records, baseline)


class ActionableApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import main as main_module
        from app.services import database

        cls.database = database
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.original_db = database.DATABASE_PATH
        database.DATABASE_PATH = Path(cls.tmp.name) / "actionable_test.db"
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

    def test_api_accepts_source_fields_and_returns_actionable_diagnosis_and_verification(self):
        client = self.client
        app_id = "actionable-app"
        r = client.post("/api/v1/applications", json={"application_id": app_id, "name": "Actionable Test"})
        self.assertIn(r.status_code, (200, 409))

        base = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
        for i in range(20):
            for service, metric, value in (
                ("backend", "latency", 0.4 + (i % 3) * 0.02),
                ("database", "query_duration", 0.08 + (i % 2) * 0.01),
            ):
                rec = {
                    "application_id": app_id, "service": service, "signal_type": "metric",
                    "name": metric,
                    "timestamp": (base + timedelta(minutes=i)).isoformat().replace("+00:00", "Z"),
                    "value": value, "unit": "seconds",
                    "attributes": {"status": "success", "depends_on": ["database"] if service == "backend" else []},
                }
                response = client.post("/api/v1/telemetry?dataset_type=baseline", json=rec)
                self.assertEqual(response.status_code, 200, response.text)

        incident = []
        for i in range(20, 27):
            incident.append({
                "application_id": app_id, "service": "backend", "signal_type": "metric",
                "name": "latency",
                "timestamp": (base + timedelta(minutes=i)).isoformat().replace("+00:00", "Z"),
                "value": 4.5 + i * 0.1, "unit": "seconds",
                "trace_id": f"trace-{i}",
                "attributes": {"status": "slow", "depends_on": ["database"]},
            })
            incident.append({
                "application_id": app_id, "service": "database", "signal_type": "event",
                "name": "database_query_timeout",
                "timestamp": (base + timedelta(minutes=i)).isoformat().replace("+00:00", "Z"),
                "value": None,
                "message": "Database query timeout",
                "trace_id": f"trace-{i}",
                "file_path": "services/db.py",
                "function_name": "run_query",
                "line_number": 77,
                "exception_type": "QueryTimeout",
                "error_code": "DB_TIMEOUT",
                "stack_trace": "QueryTimeout at run_query (services/db.py:77)",
                "http_status": 504,
                "endpoint": "/api/items",
                "attributes": {"status": "timeout", "operation": "item_query"},
            })
        for rec in incident:
            response = client.post("/api/v1/telemetry?dataset_type=incident", json=rec)
            self.assertEqual(response.status_code, 200, response.text)

        # Validation errors are returned for invalid optional diagnostic fields.
        bad = dict(incident[0])
        bad["line_number"] = 0
        bad_response = client.post("/api/v1/telemetry?dataset_type=incident", json=bad)
        self.assertEqual(bad_response.status_code, 422)

        first = client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(first.status_code, 200, first.text)
        body = first.json()
        diagnosis = body["diagnosis"]
        self.assertEqual(diagnosis["incident_status"], "evidence_found")
        self.assertIn("incident_severity", diagnosis)
        self.assertIn("severity_basis", diagnosis)
        self.assertIn("problem_detected", diagnosis)
        self.assertTrue(diagnosis["detected_problems"])
        self.assertTrue(diagnosis["actionable_findings"])
        self.assertIn("source_context", diagnosis)
        self.assertTrue(diagnosis["source_context"]["available"])
        self.assertTrue(any(
            location.get("has_source_location")
            and location.get("file_path") == "services/db.py"
            and location.get("line_number") == 77
            for location in diagnosis["source_context"]["locations"]
        ))
        finding = next(
            item for item in diagnosis["actionable_findings"]
            if item.get("affected_service") == "database"
        )
        self.assertEqual(finding["source_location_status"], "available")
        self.assertEqual(finding["source_location"]["file_path"], "services/db.py")
        self.assertTrue(finding["troubleshooting_steps"])
        self.assertTrue(finding["verification_procedure"])
        rec = next(
            item for item in diagnosis["recommendations"]
            if item.get("related_service") == "database"
        )
        self.assertEqual(rec["rule_id"], "database_query_timeout")
        self.assertIn("database_query_timeout",
                      " ".join(rec["supporting_evidence"]).lower())
        self.assertEqual(rec["source_location"]["file_path"], "services/db.py")
        self.assertFalse(diagnosis["verification"]["available"])
        self.assertIn("diagnostic_limitations", diagnosis)
        self.assertTrue(diagnosis["detected_problems"])
        for problem in diagnosis["detected_problems"]:
            self.assertTrue(problem.get("probable_cause"))
            self.assertTrue(problem.get("recommended_action"))
            self.assertTrue(problem.get("rectification_steps"))
            self.assertTrue(problem.get("verification_steps"))
            self.assertTrue(problem.get("evidence_lines"))

        monitoring = client.get(f"/api/v1/monitoring/{app_id}")
        self.assertEqual(monitoring.status_code, 200, monitoring.text)
        live = monitoring.json()
        self.assertFalse(live["needs_analysis"])
        self.assertEqual(live["latest_run"]["run_id"], body["run_id"])
        self.assertIn("latest_telemetry_timestamp", live)

        # New incident telemetry marks the stored run as stale for live monitoring.
        new_record = {
            "application_id": app_id, "service": "backend", "signal_type": "metric",
            "name": "latency",
            "timestamp": (base + timedelta(minutes=30)).isoformat().replace("+00:00", "Z"),
            "value": 4.9, "unit": "seconds", "trace_id": "trace-live-new",
            "attributes": {"status": "slow", "depends_on": ["database"]},
        }
        ingested = client.post("/api/v1/telemetry?dataset_type=incident", json=new_record)
        self.assertEqual(ingested.status_code, 200, ingested.text)
        stale = client.get(f"/api/v1/monitoring/{app_id}").json()
        self.assertTrue(stale["needs_analysis"])
        self.assertGreaterEqual(stale["unanalyzed_incident_records"], 1)

        second = client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(second.status_code, 200, second.text)
        verification = second.json()["diagnosis"]["verification"]
        self.assertTrue(verification["available"])
        self.assertEqual(verification["previous_run_id"], body["run_id"])
        self.assertTrue(verification["signals"])
        self.assertEqual(verification["current_run_id"], second.json()["run_id"])
        fresh_live = client.get(f"/api/v1/monitoring/{app_id}").json()
        self.assertFalse(fresh_live["needs_analysis"])

        evaluation = client.get("/api/v1/evaluation/summary")
        self.assertEqual(evaluation.status_code, 200, evaluation.text)
        eval_body = evaluation.json()
        self.assertIn("available", eval_body)
        self.assertIn("source", eval_body)

        latest = client.get(f"/api/v1/rca/{app_id}/latest").json()["run"]
        self.assertIn("verification", latest["diagnosis"])
        self.assertIn("actionable_findings", latest["diagnosis"])


if __name__ == "__main__":
    unittest.main()
