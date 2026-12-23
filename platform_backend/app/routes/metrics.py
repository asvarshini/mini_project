from fastapi import APIRouter, HTTPException

from app.services.database import application_exists
from app.services.metrics import build_data_metrics

router = APIRouter(tags=["data-metrics"])


@router.get("/metrics/{application_id}")
def application_metrics(application_id: str):
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")
    return build_data_metrics(application_id)
