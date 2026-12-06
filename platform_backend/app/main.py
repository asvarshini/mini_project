
from pathlib import Path

from fastapi import FastAPI
from dotenv import load_dotenv

# Load backend environment variables before importing routes
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from app.routes.applications import router as applications_router
from app.routes.telemetry import router as telemetry_router
from app.routes.uploads import router as uploads_router
from app.routes.rca import router as rca_router

from app.services.database import initialize_database


app = FastAPI(
    title="Intelligent RCA Platform",
    description="Application-agnostic telemetry ingestion and root-cause analysis platform",
    version="0.1.0",
)

initialize_database()

app.include_router(applications_router, prefix="/api/v1")
app.include_router(telemetry_router, prefix="/api/v1")
app.include_router(uploads_router, prefix="/api/v1")
app.include_router(rca_router, prefix="/api/v1")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "intelligent-rca-platform"
    }
