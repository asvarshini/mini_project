
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

# Add the project root so this route can import rca_engine.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from rca_engine.rca_pipeline import run_rca
from app.services.database import (
    get_applications,
    get_telemetry_by_type,
)

router = APIRouter(tags=["root-cause-analysis"])


@router.post("/rca/{application_id}/analyze")
def analyze_application(application_id: str):

    # Check whether the application is registered.
    registered_ids = {
        app["application_id"] for app in get_applications()
    }

    if application_id not in registered_ids:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    # Fetch normal and incident telemetry separately.
    baseline_records = get_telemetry_by_type(
        application_id, "baseline"
    )

    incident_records = get_telemetry_by_type(
        application_id, "incident"
    )

    if not baseline_records:
        raise HTTPException(
            status_code=400,
            detail="No baseline telemetry found for this application."
        )

    if not incident_records:
        raise HTTPException(
            status_code=400,
            detail="No incident telemetry found for this application."
        )

    # Execute Member 2's RCA pipeline.
    try:
        diagnosis = run_rca(
            telemetry_records=incident_records,
            normal_baseline_records=baseline_records
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    return {
        "application_id": application_id,
        "status": "analysis_completed",
        "diagnosis": diagnosis
    }
