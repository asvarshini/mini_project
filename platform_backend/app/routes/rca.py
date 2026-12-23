import sys
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

# Add the project root so this route can import rca_engine.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from rca_engine.rca_pipeline import run_rca
from rca_engine.verification import compare_with_previous
from app.services.database import (
    application_exists,
    get_telemetry_by_type,
    get_telemetry,
    save_rca_run,
    get_latest_rca_run,
    get_rca_history,
    create_incident,
    get_incident,
    list_incidents,
    update_incident_status,
    add_incident_feedback,
    get_incident_by_run,
)

router = APIRouter(tags=["root-cause-analysis"])


def _require_application(application_id):
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")


@router.post("/rca/{application_id}/analyze")
def analyze_application(application_id: str):
    _require_application(application_id)

    baseline_records = get_telemetry_by_type(application_id, "baseline")
    incident_records = get_telemetry_by_type(application_id, "incident")

    if not baseline_records:
        raise HTTPException(
            status_code=400,
            detail="No baseline telemetry found for this application.",
        )

    if not incident_records:
        raise HTTPException(
            status_code=400,
            detail="No incident telemetry found for this application.",
        )

    previous_run = get_latest_rca_run(application_id)
    previous_incident = (
        get_incident_by_run(previous_run["run_id"]) if previous_run else None
    )

    try:
        diagnosis = run_rca(
            telemetry_records=incident_records,
            normal_baseline_records=baseline_records,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:  # pragma: no cover - defensive API boundary
        raise HTTPException(
            status_code=500,
            detail=f"RCA analysis failed: {error}",
        )

    diagnosis["verification"] = compare_with_previous(
        previous_run,
        diagnosis,
        previous_incident=previous_incident,
        current_records=incident_records,
    )

    provenance = {
        "source": "stored_telemetry",
        "baseline_records": len(baseline_records),
        "incident_records": len(incident_records),
    }

    run_id = save_rca_run(application_id, diagnosis, provenance)
    incident = create_incident(application_id, run_id, diagnosis)
    diagnosis["verification"]["current_run_id"] = run_id
    diagnosis["verification"]["current_incident_id"] = incident["incident_id"]

    return {
        "application_id": application_id,
        "status": "analysis_completed",
        "run_id": run_id,
        "incident_id": incident["incident_id"],
        "diagnosis": diagnosis,
    }


@router.get("/rca/{application_id}/latest")
def latest_rca(application_id: str):
    _require_application(application_id)
    run = get_latest_rca_run(application_id)
    if not run:
        raise HTTPException(status_code=404, detail="No RCA runs found for this application")
    incident = get_incident_by_run(run["run_id"])
    run["incident_id"] = incident["incident_id"] if incident else None
    return {"application_id": application_id, "run": run}


@router.get("/rca/{application_id}/history")
def rca_history(
    application_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    _require_application(application_id)
    history = get_rca_history(application_id, limit=limit, offset=offset)
    return {"application_id": application_id, **history}


# ---------------------------------------------
# Incidents
# ---------------------------------------------

class IncidentStatusUpdate(BaseModel):
    status: Literal["open", "investigating", "mitigated", "resolved", "closed"]
    note: str | None = Field(default=None, max_length=2000)


class IncidentFeedback(BaseModel):
    useful: bool | None = None
    correct_root_cause: str | None = Field(default=None, max_length=150)
    comment: str | None = Field(default=None, max_length=4000)
    rating: int | None = Field(default=None, ge=1, le=5)


@router.get("/incidents")
def incidents_list(
    application_id: str | None = None,
    status: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return list_incidents(
        application_id=application_id,
        status=status,
        limit=limit,
        offset=offset,
    )


@router.get("/incidents/{incident_id}")
def incident_detail(incident_id: str):
    incident = get_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.patch("/incidents/{incident_id}/status")
def incident_status(incident_id: str, payload: IncidentStatusUpdate):
    try:
        incident = update_incident_status(
            incident_id, payload.status, payload.note
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.post("/incidents/{incident_id}/feedback")
def incident_feedback(incident_id: str, payload: IncidentFeedback):
    incident = add_incident_feedback(incident_id, payload.model_dump(exclude_none=True))
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident
