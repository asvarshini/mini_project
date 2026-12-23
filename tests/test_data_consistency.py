"""Data consistency tests for RootIQ telemetry, metrics and RCA outputs.

Run from the repository root:
    platform_backend/.venv/Scripts/python.exe -m unittest tests.test_data_consistency -v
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


def make_record(app_id, service, metric, value, minute, signal_type="metric", **extra):
    base = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    record = {
        "application_id": app_id,
        "service": service,
        "signal_type": signal_type,
        "name": metric,
        "timestamp": (base + timedelta(minutes=minute)).isoformat().replace("+00:00", "Z"),
        "value": value,
        "unit": "seconds",
    }
    record.update(extra)
    return record


class DataConsistencyApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import main as main_module
        from app.services import database

        cls.database = database
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.original_db = database.DATABASE_PATH
        database.DATABASE_PATH = Path(cls.tmp.name) / "consistency_test.db"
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

    def register(self, app_id):
        response = self.client.post(
            "/api/v1/applications",
            json={"application_id": app_id, "name": app_id},
        )
        self.assertIn(response.status_code, (200, 409))

    def ingest(self, record, dataset):
        response = self.client.post(
            f"/api/v1/telemetry?dataset_type={dataset}",
            json=record,
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def seed_standard(self, app_id, baseline_count=30, incident_count=8,
                      incident_value=0.45, database_incident_value=0.09, events=0):
        self.register(app_id)
        for i in range(baseline_count):
            self.ingest(
                make_record(app_id, "backend", "latency", 0.4 + (i % 3) * 0.02, i),
                "baseline",
            )
            self.ingest(
                make_record(app_id, "database", "query_time", 0.08 + (i % 2) * 0.01, i,
                            trace_id=f"tr-{i}", span_id=f"sdb-{i}", parent_span_id=f"sbe-{i}"),
                "baseline",
            )
            # Declared dependency on the backend metric record.
            backend_record = make_record(
                app_id, "backend", "latency", 0.4 + (i % 3) * 0.02, i,
                attributes={"depends_on": ["database"]},
            )
            # The first insert above is kept; add declared metadata via a dedicated
            # record only for trace/span direction tests below.
            _ = backend_record

        for i in range(incident_count):
            self.ingest(
                make_record(app_id, "backend", "latency", incident_value + i * 0.05,
                            100 + i, trace_id=f"itr-{i}", span_id=f"ib-{i}",
                            parent_span_id=f"if-{i}",
                            attributes={"depends_on": ["database"]}),
                "incident",
            )
            self.ingest(
                make_record(app_id, "database", "query_time", database_incident_value, 100 + i,
                            trace_id=f"itr-{i}", span_id=f"idb-{i}", parent_span_id=f"ib-{i}"),
                "incident",
            )
        for i in range(events):
            self.ingest(
                make_record(app_id, "database", "database_query_timeout", None,
                            100 + i, signal_type="event", message="timeout",
                            attributes={"status": "timeout"}),
                "incident",
            )

    def analyze(self, app_id):
        response = self.client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def metrics(self, app_id):
        response = self.client.get(f"/api/v1/metrics/{app_id}")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    # ------------------------------------------------------------------
    # Core count identities
    # ------------------------------------------------------------------

    def test_authoritative_metrics_include_events_in_incident_input(self):
        app_id = "consistency-events-app"
        self.seed_standard(app_id, baseline_count=30, incident_count=8, events=2)
        self.analyze(app_id)

        data = self.metrics(app_id)
        stored = data["stored"]
        run = data["latest_run"]
        breakdown = data["incident_breakdown"]

        self.assertEqual(stored["baseline_records"], 60)
        self.assertEqual(stored["incident_records"], 18)  # 16 metric + 2 event
        self.assertEqual(stored["total_records"], 78)
        self.assertEqual(
            stored["total_records"],
            stored["baseline_records"] + stored["incident_records"] + stored["unclassified_records"],
        )

        self.assertTrue(run["matches_current_stored_data"])
        self.assertEqual(run["incident_records"], 18)
        self.assertEqual(breakdown["event_records"], 2)
        self.assertEqual(breakdown["metric_records"], 16)
        self.assertEqual(
            breakdown["detector_observations"] + breakdown["excluded_from_detector"],
            breakdown["input_records"],
        )
        self.assertEqual(breakdown["excluded_from_detector"], 2)
        self.assertEqual(
            breakdown["anomaly_observations"] + breakdown["non_anomalous_observations"],
            breakdown["detector_observations"],
        )
        self.assertEqual(run["services_analyzed"], 2)
        self.assertTrue(all(check["status"] == "passed" for check in data["checks"]))
        definitions = data["definitions"]
        for key in ("total_stored_telemetry", "baseline_records", "incident_input_records",
                    "anomaly_observations", "non_anomalous_observations",
                    "services_analyzed"):
            self.assertIn(key, definitions)

    def test_all_observations_anomalous(self):
        app_id = "consistency-all-anomalous-app"
        self.seed_standard(app_id, baseline_count=40, incident_count=6,
                           incident_value=50.0, database_incident_value=50.0)
        self.analyze(app_id)

        data = self.metrics(app_id)
        breakdown = data["incident_breakdown"]
        self.assertEqual(breakdown["anomaly_observations"], breakdown["detector_observations"])
        self.assertEqual(breakdown["non_anomalous_observations"], 0)
        self.assertTrue(all(check["status"] == "passed" for check in data["checks"]))

    def test_zero_anomalies_breakdown_is_valid(self):
        app_id = "consistency-zero-anomalies-app"
        self.register(app_id)
        for i in range(10):
            self.ingest(make_record(app_id, "backend", "latency", 0.4, i), "baseline")
        for i in range(6):
            self.ingest(make_record(app_id, "backend", "latency", 0.4, 100 + i), "incident")

        # Store a matching run with zero flagged observations.
        diagnosis = {
            "incident_status": "no_anomalies_detected",
            "summary": "No anomalies.",
            "probable_root_causes": [],
            "anomalies": [],
            "pipeline_metadata": {
                "analysis_version": "2.0",
                "input_records": 6,
                "baseline_records": 10,
                "incoming_feature_rows": 6,
                "detected_anomalies": 0,
                "dependency_services": 1,
            },
        }
        self.database.save_rca_run(app_id, diagnosis)

        data = self.metrics(app_id)
        breakdown = data["incident_breakdown"]
        self.assertEqual(breakdown["anomaly_observations"], 0)
        self.assertEqual(breakdown["non_anomalous_observations"], 6)
        self.assertEqual(
            breakdown["anomaly_observations"] + breakdown["non_anomalous_observations"],
            breakdown["detector_observations"],
        )
        self.assertTrue(all(check["status"] == "passed" for check in data["checks"]))

    # ------------------------------------------------------------------
    # Empty, missing and duplicate telemetry
    # ------------------------------------------------------------------

    def test_empty_application_and_missing_application(self):
        app_id = "consistency-empty-app"
        self.register(app_id)

        data = self.metrics(app_id)
        self.assertEqual(data["stored"]["total_records"], 0)
        self.assertIsNone(data["latest_run"])
        self.assertIsNone(data["incident_breakdown"])
        check = next(c for c in data["checks"] if c["id"] == "latest_run_matches")
        self.assertEqual(check["status"], "incomplete")

        missing = self.client.get("/api/v1/metrics/does-not-exist")
        self.assertEqual(missing.status_code, 404)

        # Missing telemetry returns clear validation errors.
        no_baseline = self.client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(no_baseline.status_code, 400)
        self.assertIn("baseline", no_baseline.json()["detail"].lower())

        self.ingest(make_record(app_id, "backend", "latency", 0.4, 0), "baseline")
        no_incident = self.client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(no_incident.status_code, 400)
        self.assertIn("incident", no_incident.json()["detail"].lower())

    def test_duplicate_telemetry_is_deduplicated_and_overlap_is_reported(self):
        app_id = "consistency-overlap-app"
        self.register(app_id)
        record = make_record(app_id, "backend", "latency", 0.4, 0)

        first = self.ingest(record, "baseline")
        second = self.ingest(record, "baseline")
        self.assertTrue(first["inserted"])
        self.assertFalse(second["inserted"])
        self.assertTrue(second["duplicate"])

        # The same content in another dataset is a separate row and is reported.
        overlap_record = self.ingest(record, "incident")
        self.assertTrue(overlap_record["inserted"])

        data = self.metrics(app_id)
        self.assertEqual(data["stored"]["baseline_records"], 1)
        self.assertEqual(data["stored"]["incident_records"], 1)
        self.assertEqual(data["stored"]["baseline_incident_overlap"], 1)
        overlap_check = next(c for c in data["checks"] if c["id"] == "baseline_incident_disjoint")
        self.assertEqual(overlap_check["status"], "failed")
        self.assertEqual(overlap_check["left"], 1)

    # ------------------------------------------------------------------
    # Sizes, multiple runs, stale results, history and pagination
    # ------------------------------------------------------------------

    def test_different_sizes_multiple_runs_and_stale_detection(self):
        app_id = "consistency-multiple-runs-app"
        self.seed_standard(app_id, baseline_count=25, incident_count=5, events=1)

        first = self.analyze(app_id)
        data = self.metrics(app_id)
        self.assertTrue(data["latest_run"]["matches_current_stored_data"])
        self.assertEqual(data["stored"]["baseline_records"], 50)
        self.assertEqual(data["stored"]["incident_records"], 11)  # 10 metric + 1 event

        # New incident data makes the stored run stale.
        self.ingest(
            make_record(app_id, "backend", "latency", 0.5, 200),
            "incident",
        )
        stale = self.metrics(app_id)
        self.assertFalse(stale["latest_run"]["matches_current_stored_data"])
        self.assertIsNone(stale["incident_breakdown"])
        stale_check = next(c for c in stale["checks"] if c["id"] == "latest_run_matches")
        self.assertEqual(stale_check["status"], "failed")

        # Re-running analysis restores a fresh breakdown with the larger input.
        second = self.analyze(app_id)
        fresh = self.metrics(app_id)
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertTrue(fresh["latest_run"]["matches_current_stored_data"])
        self.assertEqual(fresh["incident_breakdown"]["input_records"], 12)
        self.assertEqual(fresh["incident_breakdown"]["event_records"], 1)
        self.assertEqual(fresh["incident_breakdown"]["excluded_from_detector"], 1)

        history = self.client.get(f"/api/v1/rca/{app_id}/history?limit=1&offset=0")
        self.assertEqual(history.status_code, 200)
        body = history.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["run_id"], second["run_id"])

        latest = self.client.get(f"/api/v1/rca/{app_id}/latest").json()["run"]
        self.assertEqual(latest["run_id"], second["run_id"])
        self.assertEqual(latest["incident_id"], second["incident_id"])

    def test_incident_history_filtering_and_telemetry_pagination(self):
        app_id = "consistency-history-app"
        self.seed_standard(app_id, baseline_count=25, incident_count=4)
        first = self.analyze(app_id)
        second = self.analyze(app_id)

        listed = self.client.get(
            f"/api/v1/incidents?application_id={app_id}&limit=1&offset=0"
        )
        self.assertEqual(listed.status_code, 200)
        page = listed.json()
        self.assertEqual(page["total"], 2)
        self.assertEqual(len(page["items"]), 1)

        self.client.patch(
            f"/api/v1/incidents/{first['incident_id']}/status",
            json={"status": "resolved"},
        )
        resolved = self.client.get(
            f"/api/v1/incidents?application_id={app_id}&status=resolved"
        ).json()
        self.assertEqual(resolved["total"], 1)
        self.assertEqual(resolved["items"][0]["incident_id"], first["incident_id"])
        open_items = self.client.get(
            f"/api/v1/incidents?application_id={app_id}&status=open"
        ).json()
        self.assertEqual(open_items["total"], 1)
        self.assertEqual(open_items["items"][0]["incident_id"], second["incident_id"])

        # Telemetry API pagination returns the full total plus a page.
        paged = self.client.get(f"/api/v1/telemetry/{app_id}?limit=5&offset=10")
        self.assertEqual(paged.status_code, 200)
        body = paged.json()
        self.assertEqual(len(body["records"]), 5)
        self.assertEqual(body["total_records"], 58)  # 50 baseline + 8 incident
        self.assertEqual(body["pagination"]["limit"], 5)
        self.assertEqual(body["pagination"]["offset"], 10)
        self.assertEqual(body["pagination"]["returned"], 5)
        self.assertEqual(body["pagination"]["total"], 58)

        everything = self.client.get(f"/api/v1/telemetry/{app_id}").json()
        self.assertEqual(len(everything["records"]), 58)
        self.assertEqual(everything["total_records"], 58)

    def test_zero_incident_metric_observations_is_reported(self):
        app_id = "consistency-events-only-app"
        self.register(app_id)
        for i in range(20):
            self.ingest(make_record(app_id, "backend", "latency", 0.4, i), "baseline")
        self.ingest(
            make_record(app_id, "backend", "failure", None, 50,
                        signal_type="event", message="failure"),
            "incident",
        )
        response = self.client.post(f"/api/v1/rca/{app_id}/analyze")
        self.assertEqual(response.status_code, 400)
        self.assertIn("metric", response.json()["detail"].lower())

        data = self.metrics(app_id)
        self.assertEqual(data["stored"]["incident_records"], 1)
        self.assertEqual(
            data["stored"]["incident_signal_breakdown"].get("event"), 1
        )


if __name__ == "__main__":
    unittest.main()
