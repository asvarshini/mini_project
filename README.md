# RootIQ – Intelligent Root Cause Analysis Platform

**RootIQ** is an intelligent root cause analysis platform designed to analyse application telemetry, detect abnormal behaviour, identify potentially contributing services, and help developers investigate application performance issues and failures.

It provides an end-to-end workflow for telemetry collection, anomaly detection, service dependency analysis, probable root-cause ranking, and investigation through an interactive dashboard.

## 1. Problem Statement

Modern applications often consist of multiple interconnected services. When an application experiences a failure or performance degradation, identifying the service responsible can be difficult and time-consuming.

RootIQ addresses this challenge by analysing telemetry from different services, comparing incident behaviour against normal baseline behaviour, and presenting evidence-based root-cause candidates.

## 2. Key Features

- **Application Registration:** Register applications with RootIQ before receiving their telemetry.
- **HTTP Telemetry Ingestion:** Receive application telemetry through REST APIs.
- **Telemetry Storage:** Validate and store telemetry records in an SQLite database.
- **Baseline Comparison:** Compare incident-period data against normal application behaviour.
- **Anomaly Detection:** Identify unusual patterns in application telemetry using machine-learning techniques.
- **Dependency Analysis:** Examine relationships between application services.
- **Root-Cause Ranking:** Rank probable contributing services using collected evidence.
- **Evidence Collection:** Present supporting observations for the identified candidates.
- **Recommendations:** Generate suggested investigation and remediation actions.
- **AI-Powered Explanation:** Provide human-readable explanations of the analysis.
- **Interactive Dashboard:** Visualise telemetry, anomalies, service information, analytics, and RCA results.

## 3. System Architecture

RootIQ follows an end-to-end telemetry-to-analysis architecture.

```text
External Application
        |
        v
   HTTP REST API
        |
        v
Application Registration
        |
        v
 Telemetry Ingestion
        |
        v
   Data Validation
        |
        v
     Database
        |
        v
     RCA Engine
        |
        +----------------------+
        |                      |
        v                      v
  Preprocessing         Anomaly Detection
        |                      |
        +----------+-----------+
                   |
                   v
          Dependency Analysis
                   |
                   v
          Root-Cause Ranking
                   |
                   v
        Evidence & Recommendations
                   |
                   v
             RCA API
                   |
                   v
          RootIQ Dashboard
```

### Workflow

1. An external application sends telemetry to RootIQ through HTTP APIs.
2. The backend identifies the registered application and validates incoming telemetry.
3. Valid telemetry records are stored in the database.
4. The RCA endpoint retrieves baseline and incident-period records.
5. The RCA engine processes the data, detects anomalies, and analyses service dependencies.
6. Probable root causes are ranked based on available evidence.
7. Recommendations and AI-generated explanations help developers interpret the results.
8. The dashboard displays the analysis and investigation results.

## 4. Technology Stack

| Component | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Frontend | React, Vite, JavaScript |
| Database | SQLite |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn, Isolation Forest |
| Dependency Analysis | NetworkX |
| API Communication | REST APIs, HTTP, JSON |
| Visualisation | Dashboard charts and analytics |
| AI Explanation | Gemini integration |
| Development Tools | Git, GitHub, VS Code |

## 5. Main Modules

| Module | Responsibility |
|---|---|
| Platform Backend | Application registration, API handling, telemetry ingestion, and database communication |
| Preprocessing | Prepare telemetry records for analysis |
| Anomaly Detection | Identify unusual application behaviour |
| Dependency Analysis | Analyse relationships between services |
| RCA Engine | Coordinate the root-cause analysis workflow |
| Evidence Collector | Gather supporting anomaly and service evidence |
| Root-Cause Ranker | Rank probable contributing services |
| Recommendation Engine | Suggest investigation and remediation steps |
| Explanation Engine | Generate human-readable analysis explanations |
| Dashboard | Present telemetry and RCA results |

## 6. API Endpoints

The backend exposes REST APIs for application management, telemetry collection, retrieval, and root-cause analysis.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/applications` | Retrieve registered applications |
| POST | `/api/v1/telemetry` | Receive application telemetry |
| GET | `/api/v1/telemetry/{application_id}` | Retrieve telemetry records |
| POST | `/api/v1/rca/{application_id}/analyze` | Trigger root-cause analysis |

Interactive API documentation is available through FastAPI Swagger UI:

`http://127.0.0.1:8010/docs`

### Telemetry Structure

Each telemetry record supports fields such as:

- `application_id`
- `service`
- `signal_type` – log, metric, trace, or event
- `name`
- `timestamp`
- `value`
- `unit`
- `message`
- `trace_id`
- `attributes`

Telemetry can be classified as `baseline`, `incident`, or `unclassified`.

## 7. Demonstration Scenarios

RootIQ currently includes two synthetic telemetry demonstration scenarios.

### Normal Scenario

- 250 baseline telemetry records.
- Five services: Backend, Database, SerpAPI, Travel News, and Weather.
- Five metric names, with 50 records per service.
- Used as a healthy reference dataset.
- Displays telemetry and service/metric distributions without triggering incident RCA.

### Abnormal Scenario

- 275 baseline telemetry records.
- 482 total registered records in the incident scenario.
- Five services represented in the dataset.
- 87 anomalous observations identified in the demonstrated analysis.
- SerpAPI ranked as the highest probable root-cause candidate in that analysis.

The RCA results include anomaly evidence, service rankings, recommendations, and an AI-generated explanation.

**Note:** These scenarios use synthetic distributed-application telemetry. The anomaly count and root-cause rankings are analysis results, not labelled ground truth. Root-cause scores are relative heuristic rankings, not probabilities or proof of causation.

## 8. Dashboard

The RootIQ dashboard provides the following views:

- **Overview:** Summary of telemetry, anomalies, and probable root causes.
- **Incidents:** Displays incident-period telemetry records.
- **Anomalies:** Displays detected anomalous observations.
- **Services:** Summarises the services involved and available dependency information.
- **Analytics:** Shows anomaly distributions and root-cause rankings.
- **RCA Investigation:** Presents probable root causes, evidence, recommendations, and AI explanations.

## 9. Project Structure

```text
rootlq/
│
├── anomaly_detection/
│   ├── isolation_forest.py
│   ├── test_anomaly.py
│   └── README.md
│
├── dashboard/
│   ├── src/
│   │   ├── components/
│   │   │   ├── EvidencePanel.jsx
│   │   │   ├── IncidentCard.jsx
│   │   │   ├── MetricChart.jsx
│   │   │   └── ServiceGraph.jsx
│   │   ├── App.css
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   │
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
│
├── dependency_analysis/
│   ├── dependency_graph.py
│   ├── test_dependency_graph.py
│   └── README.md
│
├── documentation/
│   └── MEMBER_2_RCA_ENGINE.md
│
├── evaluation/
│   ├── evaluate_anomalies.py
│   ├── test_controlled_scenarios.py
│   ├── test_rca_ranking.py
│   └── README.md
│
├── explanation_engine/
│   ├── explanation_engine.py
│   ├── test_explanation_engine.py
│   ├── __init__.py
│   └── README.md
│
├── integrations/
│   ├── otel_collector/
│   │   └── otel-collector-config.yaml
│   └── saferoute/
│       └── README.md
│
├── platform_backend/
│   ├── app/
│   │   ├── routes/
│   │   │   ├── applications.py
│   │   │   ├── rca.py
│   │   │   ├── telemetry.py
│   │   │   ├── uploads.py
│   │   │   └── __init__.py
│   │   │
│   │   ├── schemas/
│   │   │   ├── application.py
│   │   │   ├── telemetry.py
│   │   │   └── __init__.py
│   │   │
│   │   ├── services/
│   │   │   ├── database.py
│   │   │   ├── memory_store.py
│   │   │   └── __init__.py
│   │   │
│   │   ├── main.py
│   │   └── __init__.py
│   │
│   ├── sample_data/
│   │   ├── saferoute_abnormal_telemetry.json
│   │   ├── saferoute_normal_telemetry.json
│   │   └── rootiq_sample_data.zip
│   │
│   └── requirements.txt
│
├── preprocessing/
│   ├── preprocessor.py
│   ├── test_preprocessor.py
│   └── README.md
│
├── rca_engine/
│   ├── diagnosis.py
│   ├── evidence_collector.py
│   ├── rca_pipeline.py
│   ├── recommendation_engine.py
│   ├── root_cause_ranker.py
│   ├── temporal_analysis.py
│   ├── test_rca_engine.py
│   └── README.md
│
├── tests/
│   └── README.md
│
├── README.md
└── RootIQ_Team_Handoff_README.md
```

## 10. Running the Project Locally

### Prerequisites

- Python 3.10+
- Node.js and npm
- Git

### Clone the Repository
```powershell
git clone https://github.com/RootIQ-team/rootlq.git
cd rootlq
```

### Start the Backend

```powershell
cd platform_backend

python -m venv .venv

.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

uvicorn app.main:app --reload --port 8010
```

Backend URL:

`http://127.0.0.1:8010`

Swagger documentation:

`http://127.0.0.1:8010/docs`

### Start the Frontend

Open another terminal:

```powershell
cd dashboard

npm.cmd install

npm.cmd run dev
```

Frontend URL:

`http://localhost:5173/`

Keep both the backend and frontend servers running while using the dashboard.

The project dependencies must be installed before starting the services.

## 11. Current Scope and Limitations

- The current demonstration uses synthetic telemetry rather than live production monitoring.
- Applications must be registered and send telemetry using the supported API schema.
- RCA analysis requires both baseline and incident-period telemetry.
- Root-cause rankings indicate probable candidates and require engineering investigation.
- The dashboard displays the information currently exposed by the backend APIs; it does not invent missing incident metadata or dependency details.

## 12. Future Enhancements

- Integration with additional real-world applications and telemetry sources.
- Support for more observability formats and telemetry pipelines.
- Improved dependency visualisation.
- Advanced anomaly detection and root-cause ranking.
- Historical analysis and trend monitoring.
- Enhanced investigation and remediation workflows.

## 13. Project Objective

RootIQ aims to simplify application failure investigation by transforming application telemetry into meaningful anomaly evidence and probable root-cause insights.

**Collect telemetry. Detect anomalies. Analyse dependencies. Identify probable root causes.**

---

**RootIQ – Intelligent Root Cause Analysis Platform**
