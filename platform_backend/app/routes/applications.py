
from fastapi import APIRouter, HTTPException
import sqlite3

from app.schemas.application import ApplicationCreate
from app.services.database import save_application, get_applications

router = APIRouter(tags=["applications"])


@router.post("/applications")
def register_application(payload: ApplicationCreate):
    record = payload.model_dump()

    try:
        save_application(record)
    except sqlite3.IntegrityError:
        raise HTTPException(
            status_code=409,
            detail="Application already registered"
        )

    return {**record, "created": True}


@router.get("/applications")
def list_applications():
    return get_applications()
