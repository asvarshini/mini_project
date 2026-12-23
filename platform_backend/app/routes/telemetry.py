from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.schemas.telemetry import TelemetryRecord
from app.services.database import (
    application_exists,
    save_telemetry,
    get_telemetry,
    count_telemetry,
)

router = APIRouter(tags=["telemetry"])


@router.post("/telemetry")
def ingest_telemetry(
    payload: TelemetryRecord,
    dataset_type: Literal["baseline", "incident", "unclassified"] = "unclassified",
):
    app_id = payload.application_id

    if not application_exists(app_id):
        raise HTTPException(
            status_code=404,
            detail="Register the application first",
        )

    record = payload.model_dump(mode="json")
    result = save_telemetry(record, dataset_type)

    return {
        "accepted": True,
        "duplicate": result["duplicate"],
        "inserted": result["inserted"],
        "application_id": app_id,
        "dataset_type": dataset_type,
        "message": (
            "Duplicate telemetry skipped"
            if result["duplicate"]
            else "Telemetry saved successfully"
        ),
    }


@router.get("/telemetry/{application_id}")
def retrieve_telemetry(
    application_id: str,
    limit: int | None = Query(default=None, ge=1, le=5000),
    offset: int = Query(default=0, ge=0),
):
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")

    if limit is None:
        records = get_telemetry(application_id)
        total = len(records)
    else:
        records = get_telemetry(application_id, limit=limit, offset=offset)
        total = count_telemetry(application_id)

    response = {
        "application_id": application_id,
        "records": records,
        "total_records": total,
    }
    if limit is not None:
        response["pagination"] = {
            "limit": limit,
            "offset": offset,
            "returned": len(records),
            "total": total,
        }
    return response
