# RootIQ Dashboard

React + Vite frontend for the RootIQ intelligent root-cause analysis demonstration.

## Run locally

1. Keep the FastAPI backend running at `http://127.0.0.1:8010`.
2. Run `npm.cmd install` (PowerShell) or `npm install`.
3. Run `npm.cmd run dev`.
4. Open the Vite URL shown in the terminal.

The Vite `/api` proxy forwards requests to the FastAPI backend. The dashboard currently calls:

`POST /api/v1/rca/rootiq-incident-demo/analyze`

## Data integrity notes

- The current demonstration uses synthetic historical telemetry replay, not live production monitoring.
- Incident telemetry record counts are not individual incident counts.
- Root-cause scores are relative heuristic rankings, not probabilities or proof of causation.
- The current RCA response does not include individual incident objects, time-series metrics, or dependency edge details. The UI does not fabricate these values.
