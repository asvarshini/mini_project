import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

# Load backend environment variables before importing routes
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from app.routes.applications import router as applications_router
from app.routes.telemetry import router as telemetry_router
from app.routes.uploads import router as uploads_router
from app.routes.rca import router as rca_router
from app.routes.services import router as services_router
from app.routes.simulation import router as simulation_router
from app.routes.metrics import router as metrics_router
from app.routes.monitoring import router as monitoring_router
from app.routes.evaluation import router as evaluation_router

from app.services.database import initialize_database


app = FastAPI(
    title="Intelligent RCA Platform",
    description="Application-agnostic telemetry ingestion and root-cause analysis platform",
    version="0.2.0",
)

initialize_database()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def request_correlation(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc), "error": "validation_error"},
    )


app.include_router(applications_router, prefix="/api/v1")
app.include_router(telemetry_router, prefix="/api/v1")
app.include_router(uploads_router, prefix="/api/v1")
app.include_router(rca_router, prefix="/api/v1")
app.include_router(services_router, prefix="/api/v1")
app.include_router(simulation_router, prefix="/api/v1")
app.include_router(metrics_router, prefix="/api/v1")
app.include_router(monitoring_router, prefix="/api/v1")
app.include_router(evaluation_router, prefix="/api/v1")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "intelligent-rca-platform",
        "version": "0.2.0",
    }
