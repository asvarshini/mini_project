
from typing import Literal

from fastapi import APIRouter, HTTPException

from app.schemas.telemetry import TelemetryRecord
from app.services.database import (
    get_applications,
    save_telemetry,
    get_telemetry,
)

router = APIRouter(tags=["telemetry"])


@router.post("/telemetry")
def ingest_telemetry(
    payload: TelemetryRecord,
    dataset_type: Literal["baseline", "incident", "unclassified"] = "unclassified"
):
    app_id = payload.application_id

    applications = get_applications()
    registered_ids = {
        application["application_id"]
        for application in applications
    }

    if app_id not in registered_ids:
        raise HTTPException(
            status_code=404,
            detail="Register the application first"
        )

    record = payload.model_dump(mode="json")
    save_telemetry(record, dataset_type)

    return {
        "accepted": True,
        "application_id": app_id,
        "dataset_type": dataset_type,
        "message": "Telemetry saved successfully"
    }


@router.get("/telemetry/{application_id}")
def retrieve_telemetry(application_id: str):
    applications = get_applications()
    registered_ids = {
        application["application_id"]
        for application in applications
    }

    if application_id not in registered_ids:
        raise HTTPException(
            status_code=404,
            detail="Application not found"
        )

    records = get_telemetry(application_id)

    return {
        "application_id": application_id,
        "records": records,
        "total_records": len(records)
    }
