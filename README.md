# Intelligent RCA Platform — Starter Workspace

This is the initial project scaffold for an application-agnostic Root Cause Analysis platform.
SafeRoute is intended to be the first monitored application.

## Current status
This download is a **starter scaffold**, not a finished RCA product. It includes:
- FastAPI backend with application registration and telemetry ingestion endpoints
- A shared telemetry schema
- Initial module boundaries for preprocessing, anomaly detection, dependency analysis and RCA
- An OpenTelemetry Collector example configuration
- A placeholder React dashboard directory

The ingestion example stores records in memory. Data disappears when the backend restarts.
Persistence, authentication, tenant isolation, full OpenTelemetry instrumentation, model training,
root-cause scoring and the dashboard are planned implementation stages.

## Architecture
SafeRoute / future applications
    -> OpenTelemetry Collector or validated file upload
    -> FastAPI ingestion API
    -> normalized telemetry
    -> preprocessing
    -> anomaly detection
    -> dependency and temporal analysis
    -> evidence-based root-cause ranking
    -> developer dashboard

## Requirements
- Python 3.11+
- Node.js 20+ (for the dashboard stage)

## Run the backend (Windows PowerShell)
```powershell
cd platform_backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open:
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

## First API test
Register an application:
```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/applications `
  -ContentType "application/json" `
  -Body '{"application_id":"saferoute-app","name":"SafeRoute"}'
```

Send a metric:
```powershell
$body = @{
  application_id = "saferoute-app"
  service = "hotel-search-api"
  signal_type = "metric"
  name = "request_latency"
  value = 15.2
  unit = "seconds"
  timestamp = "2026-11-30T10:30:00Z"
  attributes = @{ environment = "development" }
} | ConvertTo-Json -Depth 5

Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8000/api/v1/telemetry `
  -ContentType "application/json" `
  -Body $body
```

Fetch telemetry:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/telemetry/saferoute-app
```

## Important next steps
1. Replace in-memory storage with PostgreSQL.
2. Add authentication, API keys and tenant-level data isolation before onboarding external companies.
3. Instrument SafeRoute's FastAPI backend with OpenTelemetry.
4. Configure the Collector to export telemetry to this platform.
5. Add CSV/JSON/JSONL upload with strict validation and size limits.
6. Implement and evaluate diagnostic algorithms using controlled failure scenarios.

Never upload production logs containing passwords, API keys, access tokens or personal data without redaction and appropriate security controls.
