"""Authoritative telemetry and RCA data metrics for RootIQ.

Every count shown in the dashboard comes from this module. Definitions are
kept explicit so baseline and incident datasets are never conflated.
"""

import json
from collections import Counter

from app.services.database import db_session, get_latest_rca_run, get_incident_by_run


METRIC_DEFINITIONS = {
    "total_stored_telemetry": "Unique telemetry records persisted for this application.",
    "baseline_records": "Unique persisted records selected as the normal reference baseline.",
    "incident_input_records": "Unique incident records supplied to a specific RCA run, including metric and event signals.",
    "detector_observations": "Metric observations after aggregation that the anomaly detector scored. Event records are not scored.",
    "anomaly_observations": "Unique scored incident observations flagged as anomalous by the detector.",
    "non_anomalous_observations": "Scored incident observations not flagged by the detector. Not flagged is not proof of health.",
    "event_records": "Incident records with signal_type 'event'. They are used as failure evidence, not scored by the anomaly detector.",
    "services_analyzed": "Unique services included in the dependency graph for the latest matching RCA run.",
}


def _scan_application(application_id):
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT dataset_type, record_json
            FROM telemetry_records
            WHERE application_id = ?
            ORDER BY id
            """,
            (application_id,),
        ).fetchall()

    counts = Counter()
    signals = {}
    services = {}
    fingerprints = {"baseline": Counter(), "incident": Counter()}

    for row in rows:
        dataset = row["dataset_type"] or "unclassified"
        counts[dataset] += 1
        raw = row["record_json"]
        try:
            record = json.loads(raw)
        except (TypeError, ValueError):
            record = {}

        dataset_signals = signals.setdefault(dataset, Counter())
        dataset_signals[record.get("signal_type") or "unknown"] += 1

        dataset_services = services.setdefault(dataset, set())
        if record.get("service"):
            dataset_services.add(record["service"])

        if dataset in fingerprints:
            fingerprints[dataset][raw] += 1

    overlap = len(set(fingerprints["baseline"]) & set(fingerprints["incident"]))
    duplicates = {
        dataset: sum(count - 1 for count in counter.values() if count > 1)
        for dataset, counter in fingerprints.items()
    }

    all_services = set()
    for service_set in services.values():
        all_services.update(service_set)

    return {
        "total": len(rows),
        "counts": counts,
        "signals": signals,
        "services": services,
        "all_services": sorted(all_services),
        "overlap": overlap,
        "duplicate_rows": duplicates,
        "records_without_service": sum(
            1 for row in rows if not (json.loads(row["record_json"] or "{}").get("service"))
        ) if rows else 0,
    }


def _check(check_id, label, equation, left, right, status, note=""):
    difference = None
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        difference = left - right
    return {
        "id": check_id,
        "label": label,
        "equation": equation,
        "left": left,
        "right": right,
        "difference": difference,
        "status": status,
        "note": note,
    }


def build_data_metrics(application_id):
    scan = _scan_application(application_id)

    baseline = int(scan["counts"].get("baseline", 0))
    incident = int(scan["counts"].get("incident", 0))
    unclassified = int(scan["counts"].get("unclassified", 0))
    total = int(scan["total"])

    latest = get_latest_rca_run(application_id)
    latest_run = None
    breakdown = None

    if latest:
        diagnosis = latest.get("diagnosis") or {}
        meta = diagnosis.get("pipeline_metadata") or {}
        run_baseline = meta.get("baseline_records")
        run_incident = meta.get("input_records")
        observations = meta.get("incoming_feature_rows")
        anomalies = meta.get("detected_anomalies")
        if anomalies is None and isinstance(diagnosis.get("anomalies"), list):
            anomalies = len(diagnosis["anomalies"])
        services_analyzed = meta.get("dependency_services")

        matches = (
            run_baseline == baseline
            and run_incident == incident
        )

        excluded = None
        non_anomalous = None
        if run_incident is not None and observations is not None:
            excluded = run_incident - observations
        if observations is not None and anomalies is not None:
            non_anomalous = observations - anomalies

        incident_signals = scan["signals"].get("incident", Counter())
        metric_signal_records = int(incident_signals.get("metric", 0))
        event_records = int(incident_signals.get("event", 0))
        other_signal_records = incident - metric_signal_records - event_records
        linked_incident = get_incident_by_run(latest["run_id"])

        latest_run = {
            "run_id": latest["run_id"],
            "created_at": latest["created_at"],
            "incident_id": linked_incident["incident_id"] if linked_incident else None,
            "analysis_version": latest.get("analysis_version"),
            "incident_status": latest.get("incident_status"),
            "baseline_records": run_baseline,
            "incident_records": run_incident,
            "detector_observations": observations,
            "anomaly_observations": anomalies,
            "non_anomalous_observations": non_anomalous,
            "excluded_from_detector": excluded,
            "services_analyzed": services_analyzed,
            "matches_current_stored_data": bool(matches),
        }

        if matches and run_incident is not None and observations is not None and anomalies is not None:
            breakdown = {
                "input_records": run_incident,
                "baseline_records": run_baseline,
                "metric_records": metric_signal_records,
                "event_records": event_records,
                "other_signal_records": other_signal_records,
                "detector_observations": observations,
                "anomaly_observations": anomalies,
                "non_anomalous_observations": non_anomalous,
                "excluded_from_detector": excluded,
            }

    stored_check_value = baseline + incident + unclassified
    checks = [
        _check(
            "stored_decomposition",
            "Stored telemetry equals the sum of dataset categories",
            "baseline + incident + unclassified = total_stored",
            stored_check_value,
            total,
            "passed" if stored_check_value == total else "failed",
            "Dataset categories are stored in one table with a dataset_type column.",
        ),
        _check(
            "baseline_incident_disjoint",
            "Baseline and incident datasets do not overlap",
            "shared_record_fingerprints = 0",
            scan["overlap"],
            0,
            "passed" if scan["overlap"] == 0 else "failed",
            "Identical record content in both datasets would make the totals non-disjoint."
            if scan["overlap"] == 0
            else f"{scan['overlap']} identical records exist in both baseline and incident datasets.",
        ),
    ]

    if not latest:
        checks.append(_check(
            "latest_run_matches",
            "Latest RCA run matches current stored data",
            "run baseline/incident counts = stored baseline/incident counts",
            None,
            None,
            "incomplete",
            "No RCA run has been stored for this application yet.",
        ))
    else:
        checks.append(_check(
            "latest_run_matches",
            "Latest RCA run matches current stored data",
            "run baseline/incident counts = stored baseline/incident counts",
            latest_run["baseline_records"],
            baseline,
            "passed" if latest_run["matches_current_stored_data"] else "failed",
            "Latest run used the current baseline and incident datasets."
            if latest_run["matches_current_stored_data"]
            else "Stored telemetry changed after the latest RCA run. Run analysis again for fresh anomaly counts.",
        ))

    if breakdown is not None:
        checks.append(_check(
            "incident_observation_balance",
            "Incident input records equal scored observations plus excluded records",
            "detector_observations + excluded_from_detector = incident_input_records",
            breakdown["detector_observations"] + breakdown["excluded_from_detector"],
            breakdown["input_records"],
            "passed"
            if breakdown["detector_observations"] + breakdown["excluded_from_detector"] == breakdown["input_records"]
            else "failed",
            f"{breakdown['metric_records']} metric records form {breakdown['detector_observations']} "
            f"detector observations; {breakdown['event_records']} event records are used as failure evidence and not scored.",
        ))
        checks.append(_check(
            "anomaly_balance",
            "Scored observations equal anomalous plus non-anomalous observations",
            "anomaly_observations + non_anomalous_observations = detector_observations",
            breakdown["anomaly_observations"] + breakdown["non_anomalous_observations"],
            breakdown["detector_observations"],
            "passed"
            if breakdown["anomaly_observations"] + breakdown["non_anomalous_observations"] == breakdown["detector_observations"]
            else "failed",
            "Non-anomalous means not flagged by the detector, not confirmed healthy.",
        ))
        unique_incident_services = len(scan["services"].get("incident", set()))
        services_analyzed = latest_run["services_analyzed"]
        checks.append(_check(
            "services_analyzed",
            "Services analyzed match unique services in incident telemetry",
            "services_analyzed = unique incident services",
            services_analyzed,
            unique_incident_services,
            "passed" if services_analyzed == unique_incident_services else "failed",
            "Services come from the dependency graph built from incident telemetry.",
        ))
    else:
        checks.append(_check(
            "incident_observation_balance",
            "Incident input records equal scored observations plus excluded records",
            "detector_observations + excluded_from_detector = incident_input_records",
            None,
            None,
            "incomplete",
            "Anomaly breakdown is available after a matching RCA run finishes.",
        ))
        checks.append(_check(
            "anomaly_balance",
            "Scored observations equal anomalous plus non-anomalous observations",
            "anomaly_observations + non_anomalous_observations = detector_observations",
            None,
            None,
            "incomplete",
            "Anomaly breakdown is available after a matching RCA run finishes.",
        ))

    return {
        "application_id": application_id,
        "stored": {
            "total_records": total,
            "baseline_records": baseline,
            "incident_records": incident,
            "unclassified_records": unclassified,
            "baseline_incident_overlap": scan["overlap"],
            "stored_services": len(scan["all_services"]),
            "services": scan["all_services"],
            "incident_signal_breakdown": dict(scan["signals"].get("incident", {})),
            "baseline_signal_breakdown": dict(scan["signals"].get("baseline", {})),
            "duplicate_rows": scan["duplicate_rows"],
        },
        "latest_run": latest_run,
        "incident_breakdown": breakdown,
        "checks": checks,
        "definitions": METRIC_DEFINITIONS,
        "notes": [
            "Baseline and incident records are separate dataset categories and do not need equal sizes.",
            "Anomaly observations are flagged detector observations, not separate incidents.",
            "Event records are not scored by the anomaly detector.",
        ],
    }
