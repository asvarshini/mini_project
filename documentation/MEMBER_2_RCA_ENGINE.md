# RootIQ — Member 2: ML and RCA Engine

## 1. Overview

The Machine Learning and Root Cause Analysis module processes application telemetry, detects abnormal behaviour, analyses service dependencies, ranks probable root causes, and generates actionable recommendations.

## 2. Architecture

The pipeline consists of:

1. Telemetry validation and preprocessing.
2. Metric aggregation and feature extraction.
3. Anomaly detection using Isolation Forest.
4. Service dependency analysis using NetworkX.
5. Evidence collection and temporal analysis.
6. Probable root-cause ranking.
7. Recommendation generation.
8. Optional AI-generated explanations using Gemini.

## 3. Module Structure

| Module | Responsibility |
|---|---|
| preprocessing | Validation, timestamp normalization, aggregation and feature extraction |
| anomaly_detection | Isolation Forest-based anomaly detection |
| dependency_analysis | Service dependency graph construction and analysis |
| rca_engine | Evidence collection, temporal analysis, ranking and diagnosis |
| explanation_engine | Optional AI-generated diagnostic explanations |
| evaluation | Anomaly detection and RCA ranking evaluation |

## 4. Pipeline Entry Point

File: `rca_engine/rca_pipeline.py`

Function:

`run_rca(telemetry_records, normal_baseline_records)`

Inputs:
- Incoming application telemetry.
- Separate representative normal baseline telemetry.

Output:
- Structured RCA diagnosis.

## 5. RCA Output

The diagnosis contains:

- application_id
- incident_status
- summary
- affected_services
- anomalies
- evidence_count
- evidence
- timeline
- first_evidence
- last_evidence
- first_failure
- last_failure
- probable_root_causes
- recommendations
- confidence_note
- pipeline_metadata
- ai_explanation

Anomaly scores and root-cause ranking scores are heuristic model outputs, not probabilities.

## 6. Evaluation Results

### Anomaly Detection

Controlled evaluation:
- Training observations: 60
- Testing observations: 18
- Injected failures: 3
- True positives: 3
- True negatives: 12
- False positives: 3
- False negatives: 0
- Precision: 0.50
- Recall: 1.00
- False-positive rate: 0.20
- Detection latency: approximately 19.012 ms

### RCA Ranking

Three controlled scenarios were evaluated:
- Provider timeout — SerpAPI
- Database timeout — Database
- Weather provider timeout — Weather

Results:
- Top-1 accuracy: 100%
- Top-3 accuracy: 100%

These are results from a small, deliberately constructed evaluation set and must not be interpreted as production accuracy.

## 7. Dependency Analysis

The current sample produced:
- 5 services.
- 4 declared dependency relationships.
- 0 trace-observed dependency relationships.

Declared relationships:
- backend → serpapi
- backend → weather
- backend → travel_news
- backend → database

The graph correctly supports dependency lookup, upstream-service lookup and dependency-path analysis.

## 8. Baseline Limitations

The current normal sample contains:
- 8 telemetry records.
- 7 extracted normal feature rows.

The configured recommended minimum is 20 feature rows.

The pipeline reports baseline quality as `limited` when fewer than 20 feature rows are available. Results should therefore be treated as preliminary.

More representative, genuine healthy telemetry is required before production use.

## 9. Known Limitations

- The current evaluation datasets are small and synthetic.
- False positives remain present.
- Dependency relationships are currently declared rather than inferred from observed traces.
- Root-cause rankings are heuristic and do not establish causation.
- Gemini explanations are optional and should not replace structured diagnostic results.
- The current baseline is insufficient for reliable production anomaly detection.

## 10. Backend Integration Contract

The backend should call:

`run_rca(telemetry_records, normal_baseline_records)`

It should pass telemetry retrieved dynamically from storage and a separately maintained normal baseline.

The returned diagnosis should be stored and exposed through the backend API. Pipeline metadata can remain internal diagnostics.

## 11. Production Readiness

The ML/RCA engine has completed local development and controlled testing.

Before production use:
- Collect representative healthy telemetry.
- Test against real incidents.
- Evaluate false-positive rates on larger datasets.
- Validate the backend integration and API response.
- Verify deployment configuration and optional Gemini API key handling.

**Status:** Member 2 implementation ready for integration testing, subject to the documented data and evaluation limitations.