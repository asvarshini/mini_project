
import pandas as pd


class TemporalAnalyzer:

    def analyze(self, evidence):

        timeline = []

        for item in evidence:
            timestamp = pd.to_datetime(
                item.get("timestamp"),
                utc=True,
                errors="coerce"
            )

            if pd.isna(timestamp):
                continue

            entry = item.copy()
            entry["timestamp"] = timestamp.isoformat()
            timeline.append(entry)

        timeline.sort(key=lambda x: x["timestamp"])

        failures = [
            item for item in timeline
            if item.get("evidence_type") in {
                "failure_event", "failure_log"
            }
        ]

        return {
            "timeline": timeline,
            "first_evidence": (
                timeline[0]["timestamp"] if timeline else None
            ),
            "last_evidence": (
                timeline[-1]["timestamp"] if timeline else None
            ),
            "first_failure": (
                failures[0]["timestamp"] if failures else None
            ),
            "last_failure": (
                failures[-1]["timestamp"] if failures else None
            )
        }
