# RootIQ
## AI-Powered Intelligent Root Cause Analysis System for Distributed Applications

RootIQ is an intelligent monitoring and root-cause-analysis platform designed to help developers investigate abnormal behaviour in distributed applications.

It collects application telemetry, compares incident behaviour against a normal baseline, detects anomalies, analyses service relationships, ranks probable root-cause candidates, and presents evidence and recommendations through a web dashboard.

Instead of asking developers to manually inspect logs and metrics across multiple services, RootIQ brings diagnostic evidence together in one place.

> **Core principle:** Evidence first. RootIQ presents probable root causes supported by telemetry evidence, not unsupported claims of certainty.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Problem Statement](#2-problem-statement)
3. [Objectives](#3-objectives)
4. [How RootIQ Works](#4-how-rootiq-works)
5. [System Architecture](#5-system-architecture)
6. [Technology Stack](#6-technology-stack)
7. [Core Modules](#7-core-modules)
8. [Telemetry Data Format](#8-telemetry-data-format)
9. [RCA Demonstration](#9-rca-demonstration)
10. [Dashboard Features](#10-dashboard-features)
11. [API Reference](#11-api-reference)
12. [Project Structure](#12-project-structure)
13. [Installation and Local Setup](#13-installation-and-local-setup)
14. [Running RootIQ](#14-running-rootiq)
15. [Testing the API](#15-testing-the-api)
16. [Demo Dataset](#16-demo-dataset)
17. [Team Contributions](#17-team-contributions)
18. [Limitations](#18-limitations)
19. [Future Enhancements](#19-future-enhancements)
20. [Security and Data Handling](#20-security-and-data-handling)
21. [Contributing](#21-contributing)
22. [License](#22-license)

---

## 1. Project Overview

Modern applications are often composed of multiple interconnected services. A single user request may depend on a backend, database, external API, and several supporting services.

When one service becomes slow or unavailable, the impact can spread to dependent services. Developers may observe increased response times, timeouts, failed requests, and other symptoms without immediately knowing which service initiated the problem.

RootIQ is designed to assist with this investigation.

The platform follows this workflow:

1. Receive telemetry from an application.
2. Validate and store incoming telemetry.
3. Separate normal baseline data from incident data when required.
4. Process telemetry and extract relevant features.
5. Detect unusual behaviour using machine learning.
6. Analyse service dependencies and relationships.
7. Rank probable root-cause candidates using collected evidence.
8. Generate human-readable explanations and recommendations.
9. Present the results through an interactive dashboard.

**SafeRoute** is the first application used in the RootIQ integration work. RootIQ is a separate diagnostic platform; it does not replace or rebuild SafeRoute.

The architecture is intended to support other applications that can provide telemetry in the agreed format.

---

## 2. Problem Statement

In distributed applications, failures are not always isolated to the service where the original problem occurred.

For example:

- An external search provider becomes slow.
- The backend waits for the provider's response.
- Backend request latency increases.
- Requests may eventually time out.
- Users experience slow or failed operations.

The backend may appear to be the failing component even when the initial issue is in an external dependency.

Traditional manual investigation can require developers to inspect multiple logs, metrics, timestamps, and service relationships separately.

RootIQ aims to reduce this investigation effort by correlating telemetry evidence and ranking the services that are most likely to have initiated the incident.

---

## 3. Objectives

The primary objectives of RootIQ are:

- Build a central platform for receiving application telemetry.
- Validate telemetry using a consistent data schema.
- Store telemetry for subsequent analysis.
- Compare abnormal observations against a normal baseline.
- Detect unusual behaviour using machine learning.
- Analyse relationships between distributed services.
- Rank probable root causes using evidence.
- Identify affected services and relevant observations.
- Generate understandable explanations and recommendations.
- Present diagnostic results through a web-based dashboard.
- Keep the monitoring platform separate from the application being monitored.

---

## 4. How RootIQ Works

RootIQ follows a modular diagnostic pipeline.

### Step 1 — Telemetry Collection

The monitored application generates telemetry such as:

- Backend response time
- Database query duration
- External API response time
- Error events
- Timeout events
- Service-level metrics

The telemetry is sent to the RootIQ backend through an HTTP API.

### Step 2 — Validation and Storage

The FastAPI backend validates incoming records against the telemetry schema.

Valid records are stored in the SQLite database and associated with their application ID.

### Step 3 — Baseline and Incident Comparison

The RCA pipeline receives incident telemetry and normal baseline telemetry.

The baseline represents the expected behaviour used for comparison. The incident data represents the period being investigated.

### Step 4 — Anomaly Detection

The machine-learning component uses Isolation Forest to identify observations that differ from learned normal behaviour.

The detector identifies unusual patterns; it does not independently prove the cause of a failure.

### Step 5 — Dependency Analysis

Service relationships are analysed to understand how abnormal behaviour in one service may be associated with symptoms in another service.

NetworkX is used in the dependency-analysis component.

### Step 6 — Root-Cause Ranking

The RCA engine combines anomaly evidence, service relationships, and supporting observations to rank probable root-cause candidates.

The ranking is heuristic. A higher score indicates a higher relative ranking within that analysis, not a percentage probability.

### Step 7 — Explanation Generation

The explanation component integrates Gemini 3.5 Flash Lite to convert diagnostic findings into a human-readable explanation.

The LLM explains the structured analysis. It is not the anomaly detector and does not independently establish causality.

### Step 8 — Dashboard Presentation

The React dashboard displays:

- Telemetry counts
- Anomaly observations
- Affected services
- Probable root-cause candidates
- Supporting evidence
- Recommendations
- AI-generated explanations

---

## 5. System Architecture

```text
                  MONITORED APPLICATION
                         |
                         |
                  Telemetry Signals
                         |
                         v
                ROOTIQ FASTAPI BACKEND
                         |
                  Schema Validation
                         |
                         v
                    SQLITE DB
                         |
                  Baseline + Incident
                         |
                         v
                   RCA PIPELINE
                         |
             +-----------+-----------+
             |           |           |
             v           v           v
         Feature     Isolation    Dependency
        Processing    Forest      Analysis
             |           |           |
             +-----------+-----------+
                         |
                         v
                ROOT-CAUSE RANKING
                         |
                         v
                 EVIDENCE COLLECTION
                         |
                         v
                EXPLANATION ENGINE
                         |
                   Gemini LLM
                         |
                         v
                  STRUCTURED RCA
                         |
                         v
                 REACT DASHBOARD
```

### Architectural separation

RootIQ separates the application being monitored from the diagnostic platform.

- The monitored application produces telemetry.
- The backend receives and validates telemetry.
- The RCA engine performs analysis.
- The explanation component generates readable diagnostic text.
- The dashboard presents the results.

The frontend communicates with the backend APIs. It does not directly access the SQLite database.

---

## 6. Technology Stack

| Layer | Technologies | Purpose |
|---|---|---|
| Backend | Python, FastAPI | API services and integration |
| Validation | Pydantic | Telemetry schema validation |
| Storage | SQLite | Local telemetry persistence |
| Data processing | Pandas, NumPy | Data preparation and numerical operations |
| Machine learning | Scikit-learn | Isolation Forest anomaly detection |
| Dependency analysis | NetworkX | Service relationship analysis |
| Explanation | Gemini 3.5 Flash Lite | Human-readable diagnostic explanations |
| Frontend | React, JavaScript | Dashboard interface |
| Frontend tooling | Vite | Development server and production build |
| API communication | HTTP, Axios | Frontend/backend communication |

The technologies listed above describe the project components. Optional or future integrations should not be interpreted as automatically enabled in every deployment.

---

## 7. Core Modules

### 7.1 Backend and Telemetry Ingestion

The backend is built using FastAPI.

Responsibilities:

- Register monitored applications.
- Receive telemetry records.
- Validate incoming payloads.
- Store telemetry.
- Retrieve telemetry using an application ID.
- Trigger RCA analysis.

### 7.2 Telemetry Schema

Pydantic validates the structure and types of incoming telemetry records.

### 7.3 Preprocessing and Feature Extraction

Telemetry records are prepared for analysis. Relevant service, metric, timestamp, and event information is used by the analysis pipeline.

### 7.4 Anomaly Detection

Isolation Forest is used to identify observations that deviate from baseline behaviour.

### 7.5 Dependency Analysis

NetworkX supports the analysis of service relationships and dependency information.

### 7.6 Root-Cause Ranking

The ranking component evaluates evidence and produces an ordered list of probable root-cause candidates.

### 7.7 Explanation Engine

Gemini 3.5 Flash Lite is integrated to generate readable explanations from the RCA findings.

### 7.8 Dashboard

The React dashboard presents the analysis response in an investigation-oriented interface.

---

## 8. Telemetry Data Format

RootIQ uses a common telemetry structure.

Example:

```json
{
  "application_id": "example-application",
  "service": "backend",
  "signal_type": "metric",
  "name": "api_response_time",
  "timestamp": "2026-12-02T08:55:00Z",
  "value": 4.418,
  "unit": "seconds",
  "message": "Backend response time observation",
  "trace_id": "trace-example",
  "attributes": {
    "environment": "testing",
    "status": "success"
  }
}
```

### Field descriptions

| Field | Description |
|---|---|
| `application_id` | Identifies the monitored application |
| `service` | Service that produced the telemetry |
| `signal_type` | Type of signal: log, metric, trace, or event |
| `name` | Metric or event name |
| `timestamp` | Time at which the observation occurred |
| `value` | Numeric value, where applicable |
| `unit` | Measurement unit |
| `message` | Optional descriptive message |
| `trace_id` | Optional identifier linking related observations |
| `attributes` | Additional contextual information |

The telemetry schema is designed to support different applications, provided they send valid records using the agreed format.

---

## 9. RCA Demonstration

The current demonstration uses a synthetic telemetry dataset.

### Dataset characteristics

- Total records: 910
- Services: 5
- Signal types: predominantly metrics, with event records
- Status categories: success, error, timeout, and slow
- Observation period: approximately three hours

Services represented:

- `backend`
- `database`
- `serpapi`
- `weather`
- `travel_news`

### Baseline and incident split

For the current demonstration:

| Dataset segment | Records |
|---|---:|
| Normal baseline | 250 |
| Incident window | 154 |
| Total records used in this RCA run | 404 |

The baseline segment was selected from successful observations. The incident segment contains both successful and abnormal observations.

This split is a practical demonstration choice, not a ground-truth labelling of every observation.

### Latest verified RCA demonstration

The latest successful analysis returned:

| Result | Value |
|---|---:|
| Baseline records | 250 |
| Incident records | 154 |
| Anomaly observations | 69 |
| Services analysed | 5 |
| Dependency relationships reported | 4 |

Top-ranked candidates in the recorded successful run:

| Rank | Service | Relative heuristic score |
|---:|---|---:|
| 1 | `serpapi` | 100.00 |
| 2 | `backend` | 32.64 |
| 3 | `database` | 4.40 |
| 4 | `travel_news` | 3.55 |
| 5 | `weather` | 2.52 |

These scores are relative heuristic rankings. They are not probabilities, and correlation does not establish causation. Scores can vary between analysis runs.

### Example supporting evidence

The analysis returned evidence including:

- Abnormal `hotel_search_duration` observations.
- Repeated `provider_timeout` events.
- Increased `api_response_time` observations.
- Related service evidence involving the backend.

The engine ranked `serpapi` as the top probable root-cause candidate in the recorded run.

The result is an evidence-based hypothesis for investigation, not proof that the provider caused every downstream symptom.

---

## 10. Dashboard Features

The RootIQ dashboard provides the following sections:

### Overview

Displays the latest analysis summary, telemetry counts, anomaly count, services analysed, and root-cause candidates.

### Incidents

Provides an investigation-oriented view of the current analysis and explains the available incident evidence.

The current RCA response provides telemetry and anomaly observations rather than a separate collection of independently identified incident objects.

### Anomalies

Displays anomaly observations returned by the RCA engine, including service, metric, timestamp, and available details.

### Services

Shows the services involved in the analysis and the available dependency information.

The current response reports a dependency relationship count but does not provide all edge details needed for a complete topology visualisation.

### Analytics

Presents distributions derived from returned anomaly observations.

It does not fabricate missing production time-series or infrastructure metrics.

### RCA Investigation

Displays:

- Probable root-cause candidates
- Relative heuristic scores
- Evidence supporting candidates
- Recommendations
- AI-generated explanation
- Analysis limitations

### Settings and Help

Provide dashboard-level navigation and supporting information.

### Data integrity

The dashboard distinguishes between returned backend data and interpretation generated by the RCA engine.

The demonstration dataset is synthetic and must not be mistaken for a live production monitoring feed.

---

## 11. API Reference

The backend exposes REST endpoints through FastAPI.

Base URL during local development:

```text
http://127.0.0.1:8010
```

### Health check

```http
GET /health
```

Checks whether the backend is available.

### Register an application

```http
POST /api/v1/applications
```

Registers an application with RootIQ.

Use the request schema displayed in Swagger.

### List registered applications

```http
GET /api/v1/applications
```

Returns registered applications.

### Ingest telemetry

```http
POST /api/v1/telemetry
```

Accepts a telemetry record and stores it for the registered application.

### Retrieve telemetry

```http
GET /api/v1/telemetry/{application_id}
```

Retrieves telemetry records associated with an application.

### Preview a telemetry file

```http
POST /api/v1/uploads/preview
```

Provides file-preview functionality. Do not interpret this preview endpoint as a complete historical CSV/JSON ingestion workflow.

### Run root-cause analysis

```http
POST /api/v1/rca/{application_id}/analyze
```

Runs the RCA pipeline using the available baseline and incident telemetry for the application.

The current demonstration requires both baseline and incident records to be present for the same application ID.

### Interactive API documentation

Once the backend is running, open:

```text
http://127.0.0.1:8010/docs
```

Swagger UI can be used to inspect request schemas and test available endpoints.

---

## 12. Project Structure

The repository is organised into separate backend, analysis, integration, and dashboard areas.

```text
intelligent-rca-starter/
│
├── platform_backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── routes/
│   │   │   ├── applications.py
│   │   │   ├── telemetry.py
│   │   │   ├── uploads.py
│   │   │   └── rca.py
│   │   ├── schemas/
│   │   │   ├── application.py
│   │   │   └── telemetry.py
│   │   └── services/
│   │       └── database.py
│   ├── sample_data/
│   └── requirements.txt
│
├── rca_engine/
│   ├── rca_pipeline.py
│   ├── diagnosis.py
│   ├── evidence_collector.py
│   ├── temporal_analysis.py
│   ├── root_cause_ranker.py
│   └── recommendation_engine.py
│
├── explanation_engine/
│   └── explanation_engine.py
│
├── anomaly_detection/
│
├── dependency_analysis/
│
├── preprocessing/
│
├── integrations/
│   ├── saferoute/
│   └── otel_collector/
│
├── evaluation/
│
├── tests/
│
├── dashboard/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── App.css
│   │   └── index.css
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
│
├── README.md
└── .gitignore
```

This is a high-level guide to the project areas. Check the actual repository before assuming every directory contains a completed implementation.

---

## 13. Installation and Local Setup

### Prerequisites

Install the following:

- Python 3.10 or a compatible version supported by the backend dependencies.
- Node.js and npm.
- Git.
- A Gemini API credential if the explanation integration requires one.

### Clone the repository

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd intelligent-rca-starter
```

Replace the repository URL with the actual GitHub URL.

### Backend setup

Open a terminal in the project root.

Create a virtual environment:

**Windows PowerShell**

```powershell
cd platform_backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

Install the Python dependencies:

```powershell
pip install -r requirements.txt
```

If PowerShell blocks environment activation, use the appropriate Python executable from the virtual environment directly.

### Frontend setup

Open another terminal:

```powershell
cd dashboard
npm.cmd install
```

---

## 14. Running RootIQ

RootIQ uses separate backend and frontend development servers.

### Terminal 1 — Backend

From:

```text
intelligent-rca-starter/platform_backend
```

Run:

```powershell
.\.venv\Scripts\Activate.ps1

python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

The backend should be available at:

```text
http://127.0.0.1:8010
```

Swagger documentation:

```text
http://127.0.0.1:8010/docs
```

### Terminal 2 — Frontend

From:

```text
intelligent-rca-starter/dashboard
```

Run:

```powershell
npm.cmd run dev
```

Open the local URL printed by Vite, normally:

```text
http://localhost:5173
```

The frontend development server is configured to proxy `/api` requests to the backend at `http://127.0.0.1:8010`.

Keep both servers running while using the dashboard.

### Important first-run note

A new clone starts with a new local database. It does not automatically contain the telemetry records from the development machine.

To reproduce the RCA demonstration, first register the demonstration application and load both baseline and incident records using the project's supported telemetry/replay procedure. The analysis endpoint requires both data segments for the same application ID.

The current project instructions should be updated with the exact verified replay command and Gemini credential configuration before claiming a fully automated fresh-clone demonstration.

---

## 15. Testing the API

Use Swagger UI:

```text
http://127.0.0.1:8010/docs
```

Suggested testing order:

1. Check `GET /health`.
2. Register an application using `POST /api/v1/applications`.
3. Send a valid telemetry record using `POST /api/v1/telemetry`.
4. Retrieve records using `GET /api/v1/telemetry/{application_id}`.
5. Ensure baseline and incident records are available for the same application ID.
6. Run `POST /api/v1/rca/{application_id}/analyze`.
7. Inspect the returned diagnosis, anomalies, probable root causes, recommendations, and explanation.

### Expected RCA response concepts

The response may contain:

- `incident_status`
- `summary`
- `affected_services`
- `anomalies`
- `probable_root_causes`
- `recommendations`
- `confidence_note`
- `pipeline_metadata`
- `ai_explanation`

The exact response schema is available in the backend implementation and Swagger documentation.

---

## 16. Demo Dataset

The demonstration uses synthetic telemetry.

The dataset is intended for repeatable development and testing. It is not a record of actual production failures from SafeRoute.

The demonstration uses five services:

- Backend
- Database
- SerpAPI
- Weather
- Travel news

The original dataset contains 910 observations across approximately three hours.

The baseline and incident segments used in the latest recorded run were selected as follows:

- Baseline: 250 successful observations.
- Incident: 154 observations from the selected incident window.

This separation is a demonstration methodology. It should not be described as a formally labelled ground-truth dataset.

---

## 17. Team Contributions

RootIQ is developed as a collaborative project with three areas of responsibility.

### Member 1 — Backend, Integration and Coordination

- FastAPI backend development.
- Application registration.
- Telemetry schema and validation.
- Telemetry ingestion and retrieval.
- SQLite integration.
- RCA pipeline integration.
- API-to-dashboard integration.
- End-to-end testing and coordination.

### Member 2 — Machine Learning and RCA

- Telemetry preprocessing.
- Feature extraction.
- Isolation Forest anomaly detection.
- NetworkX dependency analysis.
- Root-cause ranking.
- Evidence collection.
- Recommendations and diagnostic output.

### Member 3 — Frontend and Dashboard

- React dashboard development.
- API integration.
- Overview and investigation views.
- Anomaly and service presentation.
- Analytics visualisation.
- Loading, empty, and error states.

The modules communicate through defined data contracts so that each component can be developed and tested independently.

---

## 18. Limitations

RootIQ is a working demonstration and development-stage platform. The following limitations should be considered:

1. **Synthetic demonstration data:** The current RCA demonstration uses synthetic telemetry rather than real production incidents.
2. **Heuristic ranking:** Root-cause scores are relative rankings, not calibrated probabilities.
3. **Correlation versus causation:** A high-ranked candidate is not automatically the proven cause.
4. **Telemetry quality:** Analysis quality depends on the completeness, consistency, and relevance of incoming telemetry.
5. **Baseline quality:** A poor or insufficient normal baseline can reduce detection reliability.
6. **Dependency information:** The quality of dependency analysis depends on the service relationships available to the engine.
7. **LLM limitations:** Generated explanations are based on the diagnostic findings and should be reviewed against the underlying evidence.
8. **Monitoring scope:** RootIQ can only analyse the signals it receives. It cannot detect arbitrary failures that leave no observable telemetry.
9. **Production readiness:** Production deployment would require further work on authentication, access control, secrets management, observability, scaling, and operational reliability.
10. **Historical file ingestion:** The file-preview API should not be confused with a complete historical CSV/JSON ingestion pipeline.

---

## 19. Future Enhancements

Potential future improvements include:

- Automated telemetry collection and OpenTelemetry integration.
- More application integrations.
- Complete CSV and JSON historical telemetry ingestion.
- RCA history and persistent diagnosis records.
- Time-window selection for investigations.
- More detailed service dependency visualisation.
- Improved anomaly evaluation and false-positive analysis.
- Calibrated confidence estimates where supported by evaluation.
- Authentication and role-based access control.
- Deployment using a production database.
- Background analysis for large telemetry streams.
- More extensive testing with real-world distributed-system incidents.

These are potential extensions and should not be interpreted as completed features.

---

## 20. Security and Data Handling

When running RootIQ:

- Do not commit API keys or credentials.
- Keep secret configuration in environment variables or an appropriate secret manager.
- Do not commit local `.env` files.
- Exclude virtual environments and local database files from Git.
- Avoid sending passwords, tokens, or unnecessary personal information as telemetry.
- Restrict access to telemetry and analysis endpoints before production deployment.
- Review third-party API and LLM data-handling requirements before sending operational data to external services.

---

## 21. Contributing

Contributions and suggestions are welcome.

A suggested workflow:

1. Fork the repository.
2. Create a feature branch.
3. Make a focused change.
4. Run the relevant backend or frontend checks.
5. Review the changes.
6. Submit a pull request with a clear description.

Avoid committing generated files, local databases, credentials, or unrelated changes.

---

## 22. License

Choose and add an appropriate open-source license before publishing the repository for reuse.

Until a license is added, all rights remain with the copyright holder and users should not assume the code is available for unrestricted reuse.

---

## Acknowledgement

RootIQ demonstrates an evidence-oriented approach to root-cause analysis in distributed applications by combining telemetry processing, machine-learning-based anomaly detection, service dependency analysis, heuristic root-cause ranking, and LLM-assisted explanations.

**RootIQ — From telemetry signals to evidence-led investigation.**
