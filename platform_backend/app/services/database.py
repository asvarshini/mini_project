
import sqlite3
import json
from pathlib import Path

# Store the database inside platform_backend
DATABASE_PATH = Path(__file__).resolve().parents[2] / "rootiq.db"


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    with get_connection() as conn:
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
                FOREIGN KEY (application_id)
                    REFERENCES applications(application_id)
            )
        """)


def save_application(record):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO applications (application_id, name)
            VALUES (?, ?)
            """,
            (record["application_id"], record["name"])
        )


def get_applications():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT application_id, name FROM applications"
        ).fetchall()

        return [dict(row) for row in rows]


def save_telemetry(record):
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO telemetry_records (application_id, record_json)
            VALUES (?, ?)
            """,
            (
                record["application_id"],
                json.dumps(record)
            )
        )


def get_telemetry(application_id):
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT record_json
            FROM telemetry_records
            WHERE application_id = ?
            ORDER BY id
            """,
            (application_id,)
        ).fetchall()

        return [json.loads(row["record_json"]) for row in rows]
