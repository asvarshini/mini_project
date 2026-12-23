import sys
import random
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))

from rca_engine.rca_pipeline import run_rca
from app.services.database import (
    application_exists,
    save_application,
    clear_application_telemetry,
    save_telemetry,
    get_telemetry_by_type,
    save_rca_run,
    create_incident,
    save_simulation_expected,
    get_simulation_expected,
)

router = APIRouter(tags=["failure-simulator"])

# Scenario definitions: expected root cause is stored separately and is never
# passed into the diagnostic engine as a feature.
SCENARIOS = {
    "database_exhaustion": {
        "label": "Database connection exhaustion",
        "expected_root_cause": "database",
        "fault_service": "database",
        "fault_metric": "db_query_duration",
        "fault_event": "database_query_timeout",
        "affected": ["backend", "frontend"],
    },
    "high_cpu": {
        "label": "High CPU usage",
        "expected_root_cause": "backend",
        "fault_service": "backend",
        "fault_metric": "cpu_usage",
        "fault_event": "cpu_saturation",
        "affected": ["frontend"],
    },
    "memory_pressure": {
        "label": "Memory pressure",
        "expected_root_cause": "backend",
        "fault_service": "backend",
        "fault_metric": "memory_usage",
        "fault_event": "memory_pressure",
        "affected": ["frontend"],
    },
    "slow_api": {
        "label": "Slow API response",
        "expected_root_cause": "backend",
        "fault_service": "backend",
        "fault_metric": "api_response_time",
        "fault_event": "slow_response",
        "affected": ["frontend"],
    },
    "external_timeout": {
        "label": "External service timeout",
        "expected_root_cause": "external_provider",
        "fault_service": "external_provider",
        "fault_metric": "provider_response_time",
        "fault_event": "provider_timeout",
        "affected": ["backend", "frontend"],
    },
    "payment_failure": {
        "label": "Payment service failure",
        "expected_root_cause": "payment",
        "fault_service": "payment",
        "fault_metric": "payment_response_time",
        "fault_event": "payment_failure",
        "affected": ["backend", "frontend"],
    },
}


class SimulationRequest(BaseModel):
    scenario: Literal[
        "database_exhaustion", "high_cpu", "memory_pressure",
        "slow_api", "external_timeout", "payment_failure",
    ]
    intensity: float = Field(default=1.0, ge=0.2, le=3.0)
    duration_minutes: int = Field(default=20, ge=5, le=120)
    seed: int = Field(default=42, ge=0, le=2_000_000_000)


def _generate_telemetry(
    scenario, intensity, duration_minutes, seed, application_id,
    return_ground_truth=False,
):
    spec = SCENARIOS[scenario]
    rng = random.Random(seed)
    ground_truth = []

    base_start = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
    baseline_minutes = 40
    incident_start = base_start + timedelta(minutes=baseline_minutes)

    services = {
        "frontend": {"metrics": {"frontend_latency": (0.15, 0.05, "seconds")}},
        "backend": {"metrics": {
            "api_response_time": (0.40, 0.08, "seconds"),
            "cpu_usage": (35.0, 5.0, "percent"),
            "memory_usage": (55.0, 4.0, "percent"),
            "error_rate": (0.5, 0.15, "percent"),
        }},
        "database": {"metrics": {
            "db_query_duration": (0.08, 0.02, "seconds"),
            "db_connection_usage": (20.0, 3.0, "percent"),
        }},
        "external_provider": {"metrics": {"provider_response_time": (0.25, 0.05, "seconds")}},
        "payment": {"metrics": {"payment_response_time": (0.30, 0.06, "seconds")}},
        "cache": {"metrics": {"cache_hit_latency": (0.02, 0.005, "seconds")}},
    }

    depends_on = {
        "backend": ["database", "external_provider", "payment", "cache"],
        "frontend": ["backend"],
        "database": [], "external_provider": [], "payment": [], "cache": [],
    }

    def make_record(service, metric, value, ts, status, dataset_type, minute_offset):
        trace_index = minute_offset
        trace_id = f"sim-trace-{trace_index:04d}"
        span_ids = {
            "frontend": f"span-front-{trace_index}",
            "backend": f"span-back-{trace_index}",
            "database": f"span-db-{trace_index}",
            "external_provider": f"span-ext-{trace_index}",
            "payment": f"span-pay-{trace_index}",
            "cache": f"span-cache-{trace_index}",
        }
        parent = {
            "frontend": None,
            "backend": span_ids["frontend"],
            "database": span_ids["backend"],
            "external_provider": span_ids["backend"],
            "payment": span_ids["backend"],
            "cache": span_ids["backend"],
        }
        metric_spec = services.get(service, {}).get("metrics", {}).get(metric)
        unit = metric_spec[2] if metric_spec else "count"

        return {
            "application_id": application_id,
            "service": service,
            "signal_type": "metric",
            "name": metric,
            "timestamp": ts.isoformat().replace("+00:00", "Z"),
            "value": round(value, 4),
            "unit": unit,
            "message": f"Synthetic {service} {metric} measurement",
            "trace_id": trace_id,
            "span_id": span_ids.get(service),
            "parent_span_id": parent.get(service),
            "attributes": {
                "environment": "simulation",
                "source": "rootiq-simulator",
                "status": status,
                "depends_on": depends_on.get(service, []),
                "simulation_scenario": scenario,
            },
        }

    records = []
    # Baseline: healthy values.
    for minute in range(baseline_minutes):
        ts = base_start + timedelta(minutes=minute)
        for service, cfg in services.items():
            for metric, (mean, sd, _unit) in cfg["metrics"].items():
                value = max(0.001, rng.gauss(mean, sd))
                records.append(make_record(service, metric, value, ts, "success", "baseline", minute))
                if return_ground_truth:
                    ground_truth.append(False)

    # Incident: fault growth over time.
    fault_service = spec["fault_service"]
    fault_metric = spec["fault_metric"]
    affected = spec["affected"]

    for minute in range(duration_minutes):
        ts = incident_start + timedelta(minutes=minute)
        progress = (minute + 1) / duration_minutes
        onset = max(0.0, progress - 0.15)

        for service, cfg in services.items():
            for metric, (mean, sd, _unit) in cfg["metrics"].items():
                status = "success"
                injected = False
                value = max(0.001, rng.gauss(mean, sd))

                if service == fault_service and metric == fault_metric:
                    value = mean + onset * intensity * mean * 9 + rng.gauss(0, sd * 0.5)
                    status = "error" if onset > 0.3 else "slow"
                    injected = onset > 0
                elif (
                    scenario == "database_exhaustion" and service == "database"
                    and metric == "db_connection_usage"
                ):
                    value = min(100.0, mean + onset * intensity * 70 + rng.gauss(0, sd))
                    status = "error" if value >= 90 else "slow" if onset > 0.2 else "success"
                    injected = onset > 0
                elif service in affected:
                    if metric in {"api_response_time", "frontend_latency"}:
                        value = mean + onset * intensity * mean * 3.5 + rng.gauss(0, sd)
                        status = "slow" if onset > 0.25 else "success"
                        injected = onset > 0.2
                    elif metric == "error_rate":
                        value = mean + onset * intensity * mean * 8 + rng.gauss(0, sd)
                        status = "error" if onset > 0.3 else "slow"
                        injected = onset > 0.2
                    elif service == "backend" and metric in {"cpu_usage", "memory_usage"}:
                        value = mean + onset * intensity * mean * 0.15
                        status = "success"
                elif service == "backend" and metric == "api_response_time" and onset > 0.2:
                    # backend is a dependency of frontend; keep healthy if not affected
                    pass

                records.append(make_record(service, metric, value, ts, status, "incident", baseline_minutes + minute))
                if return_ground_truth:
                    ground_truth.append(injected)

        # Failure events for fault service and downstream.
        if onset > 0.35 and minute % max(1, int(5 - intensity * 2)) == 0:
            fault_ts = ts.isoformat().replace("+00:00", "Z")
            ev = make_record(fault_service, fault_metric, 0, ts, "timeout", "incident", baseline_minutes + minute)
            ev["signal_type"] = "event"
            ev["name"] = spec["fault_event"]
            ev["value"] = None
            ev["unit"] = None
            ev["message"] = f"Simulated {spec['label']} on {fault_service}"
            ev["timestamp"] = fault_ts
            records.append(ev)
            if return_ground_truth:
                ground_truth.append(False)

            # Downstream timeout event at frontend slightly later.
            if "frontend" in affected and minute % 2 == 0:
                front_ev = make_record("frontend", "request_timeout", 0, ts + timedelta(seconds=30), "timeout", "incident", baseline_minutes + minute)
                front_ev["signal_type"] = "event"
                front_ev["value"] = None
                front_ev["unit"] = None
                front_ev["message"] = "Simulated frontend request timeout"
                records.append(front_ev)
                if return_ground_truth:
                    ground_truth.append(False)

    if return_ground_truth:
        return records, baseline_minutes, ground_truth
    return records, baseline_minutes


@router.get("/simulation/scenarios")
def simulation_scenarios():
    return {
        "scenarios": [
            {
                "id": key,
                "label": spec["label"],
                "affected_services": spec["affected"],
                "fault_service": spec["fault_service"],
            }
            for key, spec in SCENARIOS.items()
        ],
        "note": (
            "Simulations use isolated application IDs and deterministic seeds. "
            "Expected causes are stored separately and never given to the RCA engine."
        ),
    }


@router.post("/simulation/run")
def run_simulation(payload: SimulationRequest):
    spec = SCENARIOS[payload.scenario]
    application_id = f"sim-{payload.scenario}-{payload.seed}"

    if not application_exists(application_id):
        save_application({
            "application_id": application_id,
            "name": f"Simulation: {spec['label']} (seed {payload.seed})",
        })
    else:
        # Safe: only telemetry for this isolated simulation application is reset.
        clear_application_telemetry(application_id)

    records, _baseline_minutes = _generate_telemetry(
        payload.scenario, payload.intensity, payload.duration_minutes,
        payload.seed, application_id,
    )

    for record in records:
        # Generation phase is determined by the timestamp window.
        dataset = "baseline" if record["timestamp"] < "2026-12-10T09:40:00Z" else "incident"
        save_telemetry(record, dataset, deduplicate=False)

    save_simulation_expected(
        application_id,
        payload.scenario,
        spec["expected_root_cause"],
        {
            "intensity": payload.intensity,
            "duration_minutes": payload.duration_minutes,
            "seed": payload.seed,
        },
    )

    baseline = get_telemetry_by_type(application_id, "baseline")
    incident = get_telemetry_by_type(application_id, "incident")

    try:
        diagnosis = run_rca(telemetry_records=incident, normal_baseline_records=baseline)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    provenance = {
        "source": "simulation",
        "scenario": payload.scenario,
        "seed": payload.seed,
        "intensity": payload.intensity,
        "duration_minutes": payload.duration_minutes,
        "synthetic": True,
    }
    run_id = save_rca_run(application_id, diagnosis, provenance)
    incident_record = create_incident(application_id, run_id, diagnosis)

    candidates = diagnosis.get("probable_root_causes") or []
    predicted = candidates[0]["service"] if candidates else None
    expected = spec["expected_root_cause"]

    return {
        "application_id": application_id,
        "scenario": payload.scenario,
        "label": spec["label"],
        "params": {
            "intensity": payload.intensity,
            "duration_minutes": payload.duration_minutes,
            "seed": payload.seed,
        },
        "expected_root_cause": expected,
        "predicted_root_cause": predicted,
        "top1_correct": predicted == expected,
        "expected_in_top3": expected in [c.get("service") for c in candidates[:3]],
        "run_id": run_id,
        "incident_id": incident_record["incident_id"],
        "diagnosis": diagnosis,
        "note": (
            "Simulation telemetry is synthetic and isolated from other applications. "
            "Expected causes are stored separately from the diagnostic engine."
        ),
    }
