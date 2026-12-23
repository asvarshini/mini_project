from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.services.database import (
    application_exists,
    count_telemetry,
    get_application_monitoring,
)

router = APIRouter(tags=["monitoring"])


@router.get("/monitoring/{application_id}")
def monitoring_status(application_id: str):
    """Return a lightweight live snapshot of stored telemetry and the latest run.

    The dashboard polls this read-only endpoint. When new incident or baseline
    telemetry arrives, needs_analysis becomes true so live monitoring can rerun
    the RCA pipeline once for the new telemetry snapshot.
    """
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")

    snapshot = get_application_monitoring(application_id)
    return {
        "application_id": application_id,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "live": True,
        "poll_interval_seconds": 5,
        "total_records": count_telemetry(application_id),
        **snapshot,
        "note": (
            "Live monitoring polls stored telemetry for changes. It reruns analysis "
            "only when the stored baseline or incident snapshot no longer matches "
            "the latest RCA run."
        ),
    }
