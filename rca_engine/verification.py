"""Compare a new RCA run with the previous run for the same application.

The comparison reports whether previously abnormal signals improved, remain
abnormal, or cannot be verified. It never claims that a problem is resolved.
"""

SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "unknown": 0}
FAILURE_TYPES = {"failure_event", "failure_log", "failure_trace"}


def _normalize_key(service, name):
    return (str(service or "unknown"), str(name or "unknown"))


def _severity_score(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _metric_signals(diagnosis):
    signals = {}
    for anomaly in (diagnosis or {}).get("anomalies") or []:
        if not isinstance(anomaly, dict):
            continue
        key = _normalize_key(anomaly.get("service"), anomaly.get("metric"))
        bucket = signals.setdefault(key, {
            "service": key[0],
            "metric": key[1],
            "kind": "anomaly_metric",
            "count": 0,
            "max_severity": "unknown",
            "max_severity_score": None,
            "latest_timestamp": None,
            "evidence_ids": [],
        })
        bucket["count"] += 1
        label = str(anomaly.get("anomaly_severity") or "unknown")
        if SEVERITY_RANK.get(label, 0) > SEVERITY_RANK.get(bucket["max_severity"], 0):
            bucket["max_severity"] = label
        score = _severity_score(anomaly.get("severity_score"))
        if score is not None and (
            bucket["max_severity_score"] is None or score > bucket["max_severity_score"]
        ):
            bucket["max_severity_score"] = score
        timestamp = anomaly.get("timestamp")
        if timestamp and (
            bucket["latest_timestamp"] is None or str(timestamp) > str(bucket["latest_timestamp"])
        ):
            bucket["latest_timestamp"] = timestamp
    return signals


def _failure_signals(diagnosis):
    signals = {}
    for item in (diagnosis or {}).get("evidence") or []:
        if item.get("evidence_type") not in FAILURE_TYPES:
            continue
        key = _normalize_key(item.get("service"), item.get("name"))
        bucket = signals.setdefault(key, {
            "service": key[0],
            "metric": key[1],
            "kind": "failure_evidence",
            "count": 0,
            "max_severity": "high",
            "max_severity_score": None,
            "latest_timestamp": None,
            "evidence_ids": [],
        })
        bucket["count"] += 1
        timestamp = item.get("timestamp")
        if timestamp and (
            bucket["latest_timestamp"] is None or str(timestamp) > str(bucket["latest_timestamp"])
        ):
            bucket["latest_timestamp"] = timestamp
        if item.get("evidence_id"):
            bucket["evidence_ids"].append(item["evidence_id"])
    for bucket in signals.values():
        bucket["evidence_ids"] = sorted(set(bucket["evidence_ids"]))
    return signals


def _observed_current(records):
    metric_keys = set()
    failure_keys = set()
    services = set()
    for record in records or []:
        if not isinstance(record, dict):
            continue
        service = record.get("service")
        if service:
            services.add(str(service))
        name = record.get("name")
        signal = str(record.get("signal_type", "")).lower()
        if signal == "metric" and service and name:
            metric_keys.add(_normalize_key(service, name))
        status = str(
            record.get("status")
            or (record.get("attributes") or {}).get("status")
            or ""
        ).lower()
        is_failure = (
            status in {"error", "timeout", "failed", "failure", "exception"}
            or any(token in str(name or "").lower() for token in ("timeout", "failure", "error", "exception"))
        )
        if is_failure and service:
            failure_keys.add(_normalize_key(service, name))
    return metric_keys, failure_keys, services


def _compare_signal(previous, current, observed_keys, kind):
    key = _normalize_key(previous.get("service"), previous.get("metric"))
    current_bucket = current.get(key)
    entry = {
        "service": previous.get("service"),
        "metric": previous.get("metric"),
        "kind": kind,
        "previous_count": previous.get("count", 0),
        "current_count": current_bucket.get("count", 0) if current_bucket else 0,
        "previous_max_severity": previous.get("max_severity"),
        "current_max_severity": current_bucket.get("max_severity") if current_bucket else None,
        "previous_max_severity_score": previous.get("max_severity_score"),
        "current_max_severity_score": current_bucket.get("max_severity_score") if current_bucket else None,
        "previous_latest_timestamp": previous.get("latest_timestamp"),
        "current_latest_timestamp": current_bucket.get("latest_timestamp") if current_bucket else None,
        "previous_evidence_ids": previous.get("evidence_ids", []),
        "current_evidence_ids": current_bucket.get("evidence_ids", []) if current_bucket else [],
    }

    if key not in observed_keys:
        entry["status"] = "cannot_verify"
        entry["note"] = (
            "No current telemetry observation was found for this service and signal, "
            "so the change cannot be verified."
        )
        return entry

    if not current_bucket or current_bucket.get("count", 0) == 0:
        entry["status"] = "improved"
        entry["note"] = (
            "This signal was not flagged in the current run. "
            "This does not prove the problem is resolved."
        )
        return entry

    previous_score = previous.get("max_severity_score")
    current_score = current_bucket.get("max_severity_score")
    previous_rank = SEVERITY_RANK.get(str(previous.get("max_severity")), 0)
    current_rank = SEVERITY_RANK.get(str(current_bucket.get("max_severity")), 0)
    previous_count = previous.get("count", 0)
    current_count = current_bucket.get("count", 0)

    score_improved = (
        previous_score is not None
        and current_score is not None
        and current_score <= previous_score - 0.15
    )
    count_improved = previous_count > 0 and current_count <= previous_count / 2
    severity_improved = current_rank > 0 and current_rank < previous_rank

    if score_improved or count_improved or severity_improved:
        entry["status"] = "improved"
        entry["note"] = (
            "Fewer or lower-severity observations were flagged in the current run, "
            "but the signal is still present and is not confirmed resolved."
        )
    else:
        entry["status"] = "remains_abnormal"
        entry["note"] = "This signal is still flagged with similar or higher evidence in the current run."
    return entry


def compare_with_previous(previous_run, current_diagnosis, previous_incident=None, current_records=None):
    if not previous_run or not previous_run.get("diagnosis"):
        return {
            "available": False,
            "reason": "No previous RCA run exists for this application.",
            "summary": "No previous run is available for comparison. This is the first analysis.",
            "signals": [],
            "new_signals": [],
            "counts": {"improved": 0, "remains_abnormal": 0, "cannot_verify": 0, "new": 0},
            "note": (
                "Re-running analysis compares observations with a previous run. "
                "It does not prove that a problem is resolved."
            ),
        }

    previous_diagnosis = previous_run.get("diagnosis") or {}
    previous_metrics = _metric_signals(previous_diagnosis)
    previous_failures = _failure_signals(previous_diagnosis)
    current_metrics = _metric_signals(current_diagnosis)
    current_failures = _failure_signals(current_diagnosis)
    observed_metrics, observed_failures, current_services = _observed_current(current_records)

    signals = []
    for key in sorted(previous_metrics):
        signals.append(_compare_signal(
            previous_metrics[key], current_metrics, observed_metrics, "anomaly_metric"
        ))
    for key in sorted(previous_failures):
        # A failure signal can only be verified when the service still reports telemetry.
        service = key[0]
        observed_keys = set()
        if key in observed_failures:
            observed_keys.add(key)
        if service in current_services:
            observed_keys.add(key)
        signals.append(_compare_signal(
            previous_failures[key], current_failures, observed_keys, "failure_evidence"
        ))

    new_signals = []
    for key, bucket in sorted(current_metrics.items()):
        if key not in previous_metrics:
            new_signals.append({
                **bucket,
                "status": "new_abnormality",
                "note": "This signal was not flagged as abnormal in the previous run.",
                "previous_count": 0,
                "current_count": bucket.get("count", 0),
            })
    for key, bucket in sorted(current_failures.items()):
        if key not in previous_failures:
            new_signals.append({
                **bucket,
                "status": "new_abnormality",
                "note": "This failure evidence was not present in the previous run.",
                "previous_count": 0,
                "current_count": bucket.get("count", 0),
            })

    counts = {
        "improved": sum(1 for item in signals if item["status"] == "improved"),
        "remains_abnormal": sum(1 for item in signals if item["status"] == "remains_abnormal"),
        "cannot_verify": sum(1 for item in signals if item["status"] == "cannot_verify"),
        "new": len(new_signals),
    }

    previous_incident_id = (
        previous_incident.get("incident_id") if isinstance(previous_incident, dict) else None
    )
    if not signals and not new_signals:
        summary = "Neither the previous run nor the current run has abnormal signals to compare."
    else:
        summary = (
            f"Previous abnormal signals compared with the current run: "
            f"{counts['improved']} improved, {counts['remains_abnormal']} remain abnormal, "
            f"{counts['cannot_verify']} cannot be verified, {counts['new']} new signal(s)."
        )

    return {
        "available": True,
        "previous_run_id": previous_run.get("run_id"),
        "previous_incident_id": previous_incident_id,
        "previous_created_at": previous_run.get("created_at"),
        "summary": summary,
        "signals": signals,
        "new_signals": new_signals,
        "counts": counts,
        "note": (
            "This comparison only checks whether previously abnormal signals were flagged "
            "again. An improved or missing signal does not prove that the problem is resolved."
        ),
    }
