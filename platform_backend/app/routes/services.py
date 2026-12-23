import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

PROJECT_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "dependency_analysis"))

from dependency_analysis.dependency_graph import DependencyAnalyzer
from app.services.database import (
    application_exists,
    get_telemetry,
    get_latest_rca_run,
    list_incidents,
)

router = APIRouter(tags=["services"])


def _build_topology(application_id):
    records = get_telemetry(application_id)
    analyzer = DependencyAnalyzer()
    analyzer.build_graph(records)
    details = analyzer.get_graph_details()

    services = set(details["services"])
    for record in records:
        if record.get("service"):
            services.add(record["service"])

    for edge in details["dependencies"]:
        services.add(edge["source"])
        services.add(edge["target"])

    health_by_service = {}
    latest = get_latest_rca_run(application_id)
    diagnosis = (latest or {}).get("diagnosis") or {}
    causes = {
        c.get("service"): c for c in diagnosis.get("probable_root_causes", [])
    }
    anomalies_by_service = {}
    for anomaly in diagnosis.get("anomalies", []):
        anomalies_by_service.setdefault(anomaly.get("service"), []).append(anomaly)

    failure_services = set()
    for item in diagnosis.get("evidence", []):
        if item.get("evidence_type") in {"failure_event", "failure_log"} and item.get("service"):
            failure_services.add(item["service"])

    for service in services:
        anomaly_list = anomalies_by_service.get(service, [])
        candidate = causes.get(service)
        if service in failure_services:
            status = "failed" if anomaly_list or candidate else "degraded"
        elif anomaly_list:
            status = "anomalous"
        elif records:
            status = "healthy"
        else:
            status = "unknown"

        health_by_service[service] = {
            "service": service,
            "health": status,
            "anomaly_count": len(anomaly_list),
            "max_severity": max(
                (a.get("anomaly_severity") or "" for a in anomaly_list),
                default=None,
                key=lambda value: {"critical": 4, "high": 3, "medium": 2, "low": 1}.get(value, 0),
            ) or None,
            "candidate_rank": candidate.get("rank") if candidate else None,
            "candidate_score": candidate.get("score") if candidate else None,
        }

    return {
        "application_id": application_id,
        "services": sorted(services),
        "health": health_by_service,
        "topology": details,
        "latest_run_id": (latest or {}).get("run_id"),
        "incident_id": None,
    }


@router.get("/services/{application_id}/topology")
def service_topology(application_id: str):
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")
    data = _build_topology(application_id)
    latest = get_latest_rca_run(application_id)
    diagnosis = (latest or {}).get("diagnosis") or {}
    candidate_services = [
        c.get("service") for c in diagnosis.get("probable_root_causes", [])
    ]
    incidents = list_incidents(application_id=application_id, limit=1)["items"]
    return {
        "application_id": application_id,
        "services": data["services"],
        "nodes": [
            {
                "service": service,
                **data["health"].get(service, {"health": "unknown"}),
                "is_root_candidate": service in candidate_services,
                "candidate_rank": data["health"].get(service, {}).get("candidate_rank"),
            }
            for service in data["services"]
        ],
        "dependencies": data["topology"]["dependencies"],
        "relationship_counts": data["topology"]["relationship_counts"],
        "incomplete": data["topology"]["incomplete"],
        "missing_information": data["topology"]["missing_information"],
        "latest_run_id": data["latest_run_id"],
        "latest_incident_id": incidents[0]["incident_id"] if incidents else None,
    }


@router.get("/services/{application_id}/health")
def service_health(application_id: str):
    if not application_exists(application_id):
        raise HTTPException(status_code=404, detail="Application not found")
    data = _build_topology(application_id)
    return {
        "application_id": application_id,
        "services": list(data["health"].values()),
    }
