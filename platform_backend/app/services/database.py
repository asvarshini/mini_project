import sqlite3
import json
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

# Store the database inside platform_backend
DATABASE_PATH = Path(__file__).resolve().parents[2] / "rootiq.db"


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def db_session():
    """Commit on success, roll back on error and always close the connection."""
    connection = get_connection()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    """Apply additive schema changes without deleting existing records."""
    with db_session() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS applications (
                application_id TEXT PRIMARY KEY,
                name TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS telemetry_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id TEXT NOT NULL,
                record_json TEXT NOT NULL,
                dataset_type TEXT NOT NULL DEFAULT 'unclassified',
                FOREIGN KEY (application_id)
                    REFERENCES applications(application_id)
            )
        """)

        # Add the column to an existing database if it is missing.
        columns = {
            row["name"]
            for row in conn.execute(
                "PRAGMA table_info(telemetry_records)"
            ).fetchall()
        }

        if "dataset_type" not in columns:
            conn.execute("""
                ALTER TABLE telemetry_records
                ADD COLUMN dataset_type TEXT NOT NULL DEFAULT 'unclassified'
            """)

        # Persistent RCA runs.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rca_runs (
                run_id TEXT PRIMARY KEY,
                application_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                analysis_version TEXT,
                status TEXT,
                incident_status TEXT,
                summary TEXT,
                top_candidate TEXT,
                diagnosis_json TEXT NOT NULL,
                baseline_quality_json TEXT,
                dataset_provenance_json TEXT,
                FOREIGN KEY (application_id)
                    REFERENCES applications(application_id)
            )
        """)

        # Persistent incident records linked to RCA runs.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS incidents (
                incident_id TEXT PRIMARY KEY,
                application_id TEXT NOT NULL,
                rca_run_id TEXT,
                title TEXT,
                status TEXT NOT NULL DEFAULT 'open',
                severity TEXT,
                detected_at TEXT,
                probable_root_cause TEXT,
                diagnosis_json TEXT,
                feedback_json TEXT,
                resolution_json TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (application_id)
                    REFERENCES applications(application_id)
            )
        """)

        # Expected causes for simulation runs are kept separate from the
        # diagnostic engine so they can never leak into analysis inputs.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS simulation_expected (
                expected_id TEXT PRIMARY KEY,
                application_id TEXT NOT NULL,
                scenario TEXT NOT NULL,
                expected_root_cause TEXT NOT NULL,
                params_json TEXT,
                created_at TEXT NOT NULL
            )
        """)

        # Helpful indexes (do not alter existing data).
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_telemetry_app_type
            ON telemetry_records(application_id, dataset_type)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_rca_runs_app_created
            ON rca_runs(application_id, created_at)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_incidents_app_created
            ON incidents(application_id, created_at)
        """)


# ---------------------------------------------
# Applications
# ---------------------------------------------

def save_application(record):
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO applications (application_id, name)
            VALUES (?, ?)
            """,
            (record["application_id"], record["name"]),
        )


def get_applications():
    with db_session() as conn:
        rows = conn.execute(
            "SELECT application_id, name FROM applications ORDER BY rowid"
        ).fetchall()
        return [dict(row) for row in rows]


def application_exists(application_id):
    with db_session() as conn:
        row = conn.execute(
            "SELECT 1 FROM applications WHERE application_id = ?",
            (application_id,),
        ).fetchone()
        return row is not None


# ---------------------------------------------
# Telemetry
# ---------------------------------------------

def save_telemetry(record, dataset_type="unclassified", deduplicate=True):
    if dataset_type not in {"baseline", "incident", "unclassified"}:
        raise ValueError("Invalid dataset_type")

    serialized = json.dumps(record, sort_keys=True)

    with db_session() as conn:
        if deduplicate:
            existing = conn.execute(
                """
                SELECT 1 FROM telemetry_records
                WHERE application_id = ? AND dataset_type = ?
                  AND record_json = ?
                LIMIT 1
                """,
                (record["application_id"], dataset_type, serialized),
            ).fetchone()
            if existing:
                return {"inserted": False, "duplicate": True}

        conn.execute(
            """
            INSERT INTO telemetry_records
                (application_id, record_json, dataset_type)
            VALUES (?, ?, ?)
            """,
            (record["application_id"], serialized, dataset_type),
        )
        return {"inserted": True, "duplicate": False}


def get_telemetry(application_id, limit=None, offset=0):
    query = """
        SELECT record_json
        FROM telemetry_records
        WHERE application_id = ?
        ORDER BY id
    """
    params = [application_id]

    if limit is not None:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])

    with db_session() as conn:
        rows = conn.execute(query, params).fetchall()
        return [json.loads(row["record_json"]) for row in rows]


def count_telemetry(application_id):
    with db_session() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total FROM telemetry_records WHERE application_id = ?",
            (application_id,),
        ).fetchone()
        return int(row["total"])


def get_telemetry_by_type(application_id, dataset_type):
    if dataset_type not in {"baseline", "incident"}:
        raise ValueError("dataset_type must be baseline or incident")

    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT record_json
            FROM telemetry_records
            WHERE application_id = ? AND dataset_type = ?
            ORDER BY id
            """,
            (application_id, dataset_type),
        ).fetchall()
        return [json.loads(row["record_json"]) for row in rows]


def clear_application_telemetry(application_id):
    """Used only for isolated simulation applications created by RootIQ."""
    with db_session() as conn:
        conn.execute(
            "DELETE FROM telemetry_records WHERE application_id = ?",
            (application_id,),
        )


def get_application_monitoring(application_id):
    """Build a read-only monitoring snapshot for live polling."""
    baseline = get_telemetry_by_type(application_id, "baseline")
    incident = get_telemetry_by_type(application_id, "incident")
    all_records = get_telemetry(application_id)
    latest = get_latest_rca_run(application_id)

    latest_run = None
    meta = {}
    latest_incident = None
    needs_analysis = False
    unanalyzed_incident = len(incident)
    can_analyze = bool(baseline) and bool(incident)

    if latest:
        latest_incident = get_incident_by_run(latest.get("run_id"))
        meta = (latest.get("diagnosis") or {}).get("pipeline_metadata") or {}
        run_baseline = meta.get("baseline_records")
        run_incident = meta.get("input_records")
        matches = run_baseline == len(baseline) and run_incident == len(incident)
        needs_analysis = can_analyze and not matches
        if run_incident is not None:
            unanalyzed_incident = max(0, len(incident) - int(run_incident))
        latest_run = {
            "run_id": latest.get("run_id"),
            "incident_id": latest_incident.get("incident_id") if latest_incident else None,
            "created_at": latest.get("created_at"),
            "incident_status": latest.get("incident_status"),
            "top_candidate": latest.get("top_candidate"),
            "baseline_records": run_baseline,
            "incident_records": run_incident,
            "matches_current_data": bool(matches),
        }
    elif can_analyze:
        needs_analysis = True

    latest_record = None
    latest_timestamp = None
    for record in all_records:
        raw_timestamp = record.get("timestamp")
        if not raw_timestamp:
            continue
        try:
            parsed = datetime.fromisoformat(str(raw_timestamp).replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
        except ValueError:
            continue
        if latest_timestamp is None or parsed > latest_timestamp:
            latest_timestamp = parsed
            latest_record = {
                "service": record.get("service"),
                "signal_type": record.get("signal_type"),
                "name": record.get("name"),
                "timestamp": raw_timestamp,
                "value": record.get("value"),
                "status": record.get("status")
                or (record.get("attributes") or {}).get("status"),
            }

    return {
        "baseline_records": len(baseline),
        "incident_records": len(incident),
        "unclassified_records": max(0, len(all_records) - len(baseline) - len(incident)),
        "latest_telemetry_timestamp": latest_timestamp.isoformat() if latest_timestamp else None,
        "latest_signal": latest_record,
        "latest_run": latest_run,
        "can_analyze": can_analyze,
        "needs_analysis": needs_analysis,
        "unanalyzed_incident_records": unanalyzed_incident,
    }


# ---------------------------------------------
# RCA runs
# ---------------------------------------------

def save_rca_run(application_id, diagnosis, provenance=None):
    run_id = f"run-{uuid.uuid4().hex[:12]}"
    metadata = diagnosis.get("pipeline_metadata") or {}
    causes = diagnosis.get("probable_root_causes") or []

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO rca_runs (
                run_id, application_id, created_at, analysis_version, status,
                incident_status, summary, top_candidate, diagnosis_json,
                baseline_quality_json, dataset_provenance_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                application_id,
                utc_now(),
                metadata.get("analysis_version"),
                "analysis_completed",
                diagnosis.get("incident_status"),
                diagnosis.get("summary"),
                causes[0].get("service") if causes else None,
                json.dumps(diagnosis, default=str),
                json.dumps(metadata.get("baseline_quality") or {}, default=str),
                json.dumps(provenance or {}, default=str),
            ),
        )
    return run_id


def _row_to_run(row, include_diagnosis=True):
    if row is None:
        return None
    result = {
        "run_id": row["run_id"],
        "application_id": row["application_id"],
        "created_at": row["created_at"],
        "analysis_version": row["analysis_version"],
        "status": row["status"],
        "incident_status": row["incident_status"],
        "summary": row["summary"],
        "top_candidate": row["top_candidate"],
        "baseline_quality": json.loads(row["baseline_quality_json"] or "{}"),
        "dataset_provenance": json.loads(row["dataset_provenance_json"] or "{}"),
    }
    if include_diagnosis:
        result["diagnosis"] = json.loads(row["diagnosis_json"] or "{}")
    return result


def get_latest_rca_run(application_id):
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM rca_runs
            WHERE application_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (application_id,),
        ).fetchone()
        return _row_to_run(row)


def get_rca_history(application_id, limit=20, offset=0):
    with db_session() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM rca_runs WHERE application_id = ?",
            (application_id,),
        ).fetchone()["n"]
        rows = conn.execute(
            """
            SELECT * FROM rca_runs
            WHERE application_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
            """,
            (application_id, limit, offset),
        ).fetchall()
        items = [_row_to_run(row, include_diagnosis=False) for row in rows]
    return {"total": int(total), "limit": limit, "offset": offset, "items": items}


# ---------------------------------------------
# Incidents
# ---------------------------------------------

VALID_INCIDENT_STATUSES = {"open", "investigating", "mitigated", "resolved", "closed"}


def create_incident(application_id, run_id, diagnosis):
    incident_id = f"inc-{uuid.uuid4().hex[:12]}"
    now = utc_now()
    causes = diagnosis.get("probable_root_causes") or []
    top = causes[0].get("service") if causes else None
    first_failure = diagnosis.get("first_failure") or diagnosis.get("first_abnormal")

    raw_severity = diagnosis.get("incident_severity") or diagnosis.get("severity")
    if raw_severity not in {"critical", "high", "medium", "low", "unknown", "none"}:
        raw_severity = None

    if diagnosis.get("incident_status") == "insufficient_baseline":
        severity = "unknown"
    elif raw_severity in (None, "none"):
        severity = "low"
        if causes:
            failing_services = sum(
                1 for cause in causes if "failure_event" in (cause.get("component_scores") or {})
                and (cause.get("component_scores") or {}).get("failure_event", 0) > 0
            )
            top_score = causes[0].get("score", 0)
            if top_score >= 85 or failing_services >= 2:
                severity = "high"
            elif top_score >= 55:
                severity = "medium"
    else:
        severity = raw_severity

    title = (
        f"Incident on {application_id}"
        + (f": {top} probable root cause" if top else "")
    )

    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO incidents (
                incident_id, application_id, rca_run_id, title, status,
                severity, detected_at, probable_root_cause, diagnosis_json,
                feedback_json, resolution_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                incident_id, application_id, run_id, title, "open",
                severity, first_failure, top,
                json.dumps(diagnosis, default=str), None, None, now, now,
            ),
        )
    return get_incident(incident_id)


def _row_to_incident(row, include_diagnosis=True):
    if row is None:
        return None
    result = {
        "incident_id": row["incident_id"],
        "application_id": row["application_id"],
        "rca_run_id": row["rca_run_id"],
        "title": row["title"],
        "status": row["status"],
        "severity": row["severity"],
        "detected_at": row["detected_at"],
        "probable_root_cause": row["probable_root_cause"],
        "feedback": json.loads(row["feedback_json"]) if row["feedback_json"] else None,
        "resolution": json.loads(row["resolution_json"]) if row["resolution_json"] else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_diagnosis:
        result["diagnosis"] = json.loads(row["diagnosis_json"] or "{}")
    return result


def get_incident(incident_id):
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM incidents WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()
        return _row_to_incident(row)


def list_incidents(application_id=None, status=None, limit=20, offset=0):
    clauses = []
    params = []

    if application_id:
        clauses.append("application_id = ?")
        params.append(application_id)
    if status:
        clauses.append("status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with db_session() as conn:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM incidents {where}", params
        ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT * FROM incidents {where}
            ORDER BY created_at DESC, rowid DESC
            LIMIT ? OFFSET ?
            """,
            params + [limit, offset],
        ).fetchall()
        items = [_row_to_incident(row, include_diagnosis=False) for row in rows]

    return {"total": int(total), "limit": limit, "offset": offset, "items": items}


def get_incident_by_run(run_id):
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM incidents
            WHERE rca_run_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (run_id,),
        ).fetchone()
        return _row_to_incident(row)


def update_incident_status(incident_id, status, resolution_note=None):
    if status not in VALID_INCIDENT_STATUSES:
        raise ValueError(
            f"Invalid status. Allowed: {sorted(VALID_INCIDENT_STATUSES)}"
        )

    now = utc_now()

    with db_session() as conn:
        existing = conn.execute(
            "SELECT resolution_json FROM incidents WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()

        if existing is None:
            return None

        resolution = json.loads(existing["resolution_json"]) if existing["resolution_json"] else {}
        if resolution_note:
            resolution["note"] = resolution_note
            resolution["recorded_at"] = now

        conn.execute(
            """
            UPDATE incidents
            SET status = ?, resolution_json = ?, updated_at = ?
            WHERE incident_id = ?
            """,
            (
                status,
                json.dumps(resolution) if resolution else None,
                now,
                incident_id,
            ),
        )

    return get_incident(incident_id)


def add_incident_feedback(incident_id, feedback):
    now = utc_now()

    with db_session() as conn:
        existing = conn.execute(
            "SELECT feedback_json FROM incidents WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()

        if existing is None:
            return None

        history = []
        if existing["feedback_json"]:
            try:
                history = json.loads(existing["feedback_json"])
                if isinstance(history, dict):
                    history = [history]
            except (TypeError, ValueError):
                history = []

        entry = {**feedback, "recorded_at": now}
        history.append(entry)

        conn.execute(
            """
            UPDATE incidents
            SET feedback_json = ?, updated_at = ?
            WHERE incident_id = ?
            """,
            (json.dumps(history, default=str), now, incident_id),
        )

    return get_incident(incident_id)


# ---------------------------------------------
# Simulation expected causes
# ---------------------------------------------

def save_simulation_expected(application_id, scenario, expected_root_cause, params=None):
    expected_id = f"exp-{uuid.uuid4().hex[:12]}"
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO simulation_expected (
                expected_id, application_id, scenario,
                expected_root_cause, params_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                expected_id,
                application_id,
                scenario,
                expected_root_cause,
                json.dumps(params or {}, default=str),
                utc_now(),
            ),
        )
    return expected_id


def get_simulation_expected(application_id):
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT * FROM simulation_expected
            WHERE application_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT 1
            """,
            (application_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "expected_id": row["expected_id"],
            "application_id": row["application_id"],
            "scenario": row["scenario"],
            "expected_root_cause": row["expected_root_cause"],
            "params": json.loads(row["params_json"] or "{}"),
            "created_at": row["created_at"],
        }
