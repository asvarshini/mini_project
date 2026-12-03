# RootIQ — Project Status and Team Handoff
## CREATE BRANCH BEFORE WORK ON IT PLEASE DONT PUSH TO ORGINAL MAIN BRACH CODE BASE

## 1. Project overview

RootIQ is an intelligent root-cause-analysis project. The current demonstration integrates SafeRoute as the source application.

The intended workflow is:

1. SafeRoute generates telemetry.
2. SafeRoute sends telemetry to the RootIQ FastAPI backend.
3. RootIQ validates and stores telemetry in SQLite.
4. The backend supplies telemetry records to the RCA/ML engine.
5. The RCA engine detects anomalies, analyses service dependencies and ranks probable root causes.
6. The backend stores and exposes RCA results through APIs.
7. The React dashboard displays telemetry, anomalies, evidence and recommendations.

## 2. Current project status

### Member 1 — Backend and SafeRoute integration

Completed and verified in local development:

- Connected SafeRoute to the RootIQ backend using HTTP.
- Added telemetry ingestion and validation.
- Stored received telemetry in SQLite.
- Implemented telemetry retrieval by application ID.
- Verified that SafeRoute-generated telemetry can be retrieved from the backend running locally on port `8010`.

Current local backend URL: `http://127.0.0.1:8010`

Verified endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/telemetry` | Receive telemetry records |
| GET | `/api/v1/telemetry/{application_id}` | Retrieve telemetry for an application |

SafeRoute application ID used for the live integration: `mnvVSG4OG5aiDWkgh8D5`

Still to do:

- Agree on the telemetry input and RCA output contract with Member 2.
- Integrate Member 2's Python RCA pipeline into the backend.
- Add an API to trigger an RCA run for an application and selected telemetry batch/window.
- Store RCA results.
- Add an API to retrieve the latest RCA result and, if needed, analysis history.
- Connect and test the frontend with the telemetry and RCA APIs.
- Complete an end-to-end demonstration.

For the first demo, use a manual "Run RCA" action. Batch/background automation can be added after the manual workflow works reliably.

## 3. Dataset information

Two sample datasets are being supplied for Member 2's initial development.

### Normal SafeRoute sample

File: `sample_data/saferoute_telemetry_sample.json`

- Contains 8 records from the earlier SafeRoute telemetry retrieval.
- The 8 records had `success` status.
- It is a small initial sample, not a sufficient historical baseline by itself.
- Its application ID is `mnvVSG4OG5aiDWkgh8D5`.

### Abnormal sample

File: `sample_data/saferoute_abnormal_telemetry.json`

- Contains 90 records extracted from a separate, larger synthetic dataset.
- The extracted records include 77 records marked `error`, 7 marked `timeout`, and 6 marked `slow`.
- It is a filtered abnormal subset, not a complete independent history.
- Its source dataset uses a different application ID (`saferoute-demo`).
- It must be labelled as synthetic test data, not real SafeRoute production incidents.

Supporting notes: `sample_data/abnormal_scenario_notes.json`

The notes describe the scenarios represented in the source data. Use them for evaluation and test interpretation, not as input features for the ML model. Feeding the expected cause into the model would leak the answer.

### Important dataset handling

- Preserve the original normal sample.
- Preserve the original full mixed dataset if it is available in the shared repository.
- Do not merge the two samples and pretend they are one continuous incident.
- Clearly identify dataset source and application ID in the dashboard.
- The 8-record normal sample is small. Member 2 should state this limitation and request more normal telemetry if needed.
- A filtered abnormal-only sample is useful for testing but is not sufficient by itself to train or validate a reliable anomaly detector.
- The candidate cause in scenario notes is a hypothesis to test, not guaranteed ground truth.

## 4. Member 2 — Machine Learning and Root Cause Analysis

Responsibilities:

1. Load and inspect both normal and abnormal samples.
2. Validate the telemetry schema and parse timestamps.
3. Preprocess metric and event records.
4. Create features using service, metric, timestamp and suitable time windows.
5. Establish a baseline from normal telemetry, while accounting for the small sample size.
6. Detect unusual behaviour using Isolation Forest or another justified approach.
7. Analyse service dependencies using NetworkX and the available dependency evidence.
8. Rank probable root causes using anomaly timing, service relationships and supporting evidence.
9. Identify affected services.
10. Generate human-readable explanations and recommendations.
11. Return structured JSON to Member 1's backend.
12. Document limitations, false positives and how the engine was evaluated.

Suggested Python interface:

```python
def run_rca(telemetry_records):
    # Validate and preprocess
    # Extract features
    # Detect anomalies
    # Analyse service dependencies
    # Rank probable root causes
    # Generate evidence and recommendations
    return rca_result
```

Proposed output contract (to be agreed with Member 1):

```json
{
  "application_id": "example-application-id",
  "anomalies": [],
  "affected_services": [],
  "probable_root_causes": [],
  "recommendations": []
}
```

The final pipeline must accept telemetry records dynamically from the backend. The JSON files are for initial independent development and repeatable testing; they should not be the permanent data source.

Do not state that a service is the definite cause unless the evidence supports that conclusion. Prefer "probable root cause" and include the evidence used for ranking.

## 5. Member 3 — Frontend and Dashboard

Responsibilities:

1. Build the React dashboard.
2. Connect to the existing RootIQ telemetry GET API.
3. Display telemetry records, service names, metric names, timestamps, values and statuses.
4. Display service-wise charts and an anomaly timeline.
5. Provide clearly labelled normal/abnormal dataset comparison for the sample-data demonstration.
6. Show the dataset source and application ID; do not imply the two supplied samples are one continuous application history.
7. Add an RCA section showing detected anomalies, probable causes, evidence, affected services and confidence/severity when provided by the engine.
8. Display recommendations returned by the RCA engine.
9. Handle loading, empty and API-error states.
10. Use mock RCA results temporarily if needed, then connect to the real RCA results API.

The frontend must communicate with the RootIQ backend APIs. It must not connect directly to SQLite.

## 6. Planned backend-to-RCA APIs

These are proposed endpoints and are not yet confirmed as implemented:

| Method | Proposed endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/rca/{application_id}/run` | Trigger an RCA run |
| GET | `/api/v1/rca/{application_id}/latest` | Retrieve the latest RCA result |

Member 1 will implement these after agreeing on the input/output contract with Member 2.

## 7. Dashboard behaviour expected for the demo

The dashboard should include:

- Overview cards for telemetry volume, monitored services, anomaly count and RCA status.
- Telemetry charts grouped by service and metric.
- A normal-versus-abnormal comparison for the supplied samples.
- An anomaly timeline showing when unusual records occurred.
- An RCA panel showing probable cause, evidence and affected services.
- Recommendations for an engineer to investigate.

The dashboard must distinguish between observed facts and RCA interpretation. For example, a timeout event is observed evidence; a database being the probable root cause is an analytical conclusion that must be supported by timing and dependency evidence.

## 8. Suggested collaboration structure — proposal only

The following is a suggested future organization for the team. It is not a statement that these folders or modules already exist. Keep the current repository structure unless the team agrees to reorganize it.

```text
RootIQ/
├── README.md
├── platform_backend/       # Member 1: FastAPI, schemas, routes, database
├── sample_data/            # Shared normal/abnormal samples and notes
├── ml_engine/               # Member 2: preprocessing, detection, RCA
├── frontend/                # Member 3: React dashboard
└── docs/                    # API contracts and integration documentation
```

## 9. Local backend run command

From `D:\intelligent-rca-starter\platform_backend`:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8010
```

Local API documentation: `http://127.0.0.1:8010/docs`

## 10. Git and data safety

Before committing:

- Exclude `.venv/`, `__pycache__/`, `*.pyc`, `.env` and local database files such as `*.db`.
- Do not commit credentials, API keys or private configuration.
- Review `git status` and `git diff --cached` before committing.
- Do not use `git push --force` on the shared collaboration branch.
- Coordinate changes to shared files with the other team members.

## 11. Immediate team milestones

1. Member 1 pushes the verified backend integration and shared sample files.
2. Member 2 develops and tests the RCA pipeline using the supplied samples, documenting the limitations of the small normal sample and synthetic abnormal data.
3. Member 3 starts the dashboard using the existing telemetry API and mock RCA output if needed.
4. Member 1 integrates the real RCA pipeline and adds the RCA result APIs.
5. All members test the complete SafeRoute → RootIQ backend → RCA engine → dashboard workflow.
