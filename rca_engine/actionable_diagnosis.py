"""Structured actionable diagnosis builders.

Only values taken from evidence, candidates, recommendations or analysis
metadata are used. Missing source-code context is stated explicitly.
"""

from .diagnostic_rules import (
    DIAGNOSTIC_RULES,
    SOURCE_LOCATION_UNAVAILABLE,
    describe_evidence,
    diagnostic_context_from,
    rule_matches,
)

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "unknown": 0}
PRIORITY_ORDER = {"high": 3, "medium": 2, "low": 1}


def _evidence_ids(items):
    return sorted({
        item.get("evidence_id") for item in items if item.get("evidence_id")
    })


def _first_last_timestamp(items):
    values = sorted(
        str(item.get("timestamp"))
        for item in items
        if item.get("timestamp")
    )
    if not values:
        return None, None
    return values[0], values[-1]


def _render_rule_text(template, service):
    return str(template or "").format(service=service or "the affected service")


def _source_location_from_items(items):
    for item in items or []:
        context = diagnostic_context_from(item)
        if context and context.get("has_source_location"):
            return context
    return None


def _service_recommendation(service, recommendations):
    candidates = [
        rec for rec in (recommendations or [])
        if rec.get("related_service") == service
        and rec.get("rule_id") not in {"missing_telemetry"}
    ]
    if not candidates:
        return None

    priority = {"high": 3, "medium": 2, "low": 1}
    generic_rules = {"high_application_latency", "generic_investigation", "service_dependency_failure"}
    specific = [rec for rec in candidates if rec.get("rule_id") not in generic_rules]
    if specific:
        pool = specific
    else:
        pool = [rec for rec in candidates if rec.get("rule_id") != "service_dependency_failure"]
        if not pool:
            pool = candidates
    pool.sort(
        key=lambda rec: priority.get(str(rec.get("priority", "")).lower(), 0),
        reverse=True,
    )
    return pool[0]


def _direct_problem_rule(items):
    for rule in DIAGNOSTIC_RULES:
        if any(rule_matches(item, rule) for item in (items or [])):
            return rule
    return None


def _problem_guidance(service, items, recommendations, candidates, signal=None):
    """Attach evidence, probable cause and rectification to one detected problem."""
    rec = _service_recommendation(service, recommendations)
    direct_rule = _direct_problem_rule(items)
    generic_rules = {"high_application_latency", "generic_investigation", "service_dependency_failure"}

    def _rec_relevant(rec_item, signal_value):
        if not rec_item or not signal_value:
            return False
        signal_text = str(signal_value).lower().replace("_", " ")
        operation = str(rec_item.get("related_operation") or "").lower().replace("_", " ")
        if operation and operation != "unspecified operation":
            for token in operation.split(", "):
                token = token.strip()
                if len(token) >= 4 and (token in signal_text or signal_text in token):
                    return True
        supporting = " ".join(
            str(value) for value in (rec_item.get("supporting_evidence") or [])
        ).lower().replace("_", " ")
        return signal_text in supporting

    rec_rule_id = rec.get("rule_id") if rec else None
    direct_rule_id = direct_rule.get("id") if direct_rule else None
    direct_is_specific = bool(direct_rule and not direct_rule.get("generic"))
    use_rec = False
    use_rule = False

    if direct_is_specific:
        if rec and rec_rule_id == direct_rule_id:
            use_rec = True
        else:
            use_rule = True
    elif rec and rec_rule_id not in generic_rules and _rec_relevant(rec, signal):
        use_rec = True
    elif direct_rule is not None:
        use_rule = True
    elif rec is not None:
        use_rec = True

    if use_rec and rec is not None:
        probable_cause = rec.get("probable_reason") or rec.get("reason")
        why_suspected = rec.get("why_suspected") or rec.get("reason")
        recommended_action = rec.get("recommended_action") or rec.get("action")
        steps = list(rec.get("troubleshooting_steps") or [])
        verification_steps = list(rec.get("verification_steps") or [])
        verification_text = rec.get("verification")
        confidence = rec.get("confidence")
        uncertainty = rec.get("uncertainty")
        rule_id = rec.get("rule_id")
        rule_label = rec.get("label")
        category = rec.get("category")
        recommendation_id = rec.get("recommendation_id")
    elif use_rule and direct_rule is not None:
        probable_cause = _render_rule_text(direct_rule.get("probable_reason"), service)
        why_suspected = _render_rule_text(direct_rule.get("why"), service)
        recommended_action = _render_rule_text(direct_rule.get("action"), service)
        steps = list(direct_rule.get("troubleshooting_steps") or [])
        verification_steps = list(direct_rule.get("verification_steps") or [])
        verification_text = _render_rule_text(direct_rule.get("verification"), service)
        confidence = "low" if direct_rule.get("generic") else "medium"
        uncertainty = (
            f"Probable explanation based on {len(items or [])} collected evidence item(s). "
            "This is not a confirmed root cause."
        )
        rule_id = direct_rule.get("id")
        rule_label = direct_rule.get("label")
        category = direct_rule.get("category")
        recommendation_id = rec.get("recommendation_id") if rec else None
    elif use_rec and rec is not None:
        probable_cause = rec.get("probable_reason") or rec.get("reason")
        why_suspected = rec.get("why_suspected") or rec.get("reason")
        recommended_action = rec.get("recommended_action") or rec.get("action")
        steps = list(rec.get("troubleshooting_steps") or [])
        verification_steps = list(rec.get("verification_steps") or [])
        verification_text = rec.get("verification")
        confidence = rec.get("confidence")
        uncertainty = rec.get("uncertainty")
        rule_id = rec.get("rule_id")
        rule_label = rec.get("label")
        category = rec.get("category")
        recommendation_id = rec.get("recommendation_id")
    else:
        probable_cause = (
            "The evidence shows an abnormal signal, but no specific diagnostic rule matched it. "
            "The exact cause is not confirmed."
        )
        why_suspected = (
            f"The signal for {service} moved outside its baseline range during the incident window."
        )
        recommended_action = (
            f"Inspect logs, metrics and dependency health for {service} around the affected signal, "
            "collect missing failure evidence, then rerun the analysis."
        )
        steps = [
            f"Review the evidence listed for {service} and find its first abnormal timestamp.",
            "Check service logs, failure events and dependency calls in the same time window.",
            "Collect error status, message, exception type and trace IDs where available.",
            "Correct the confirmed fault and rerun the analysis to compare observations.",
        ]
        verification_steps = [
            "Rerun the analysis and check whether this signal is still flagged.",
        ]
        verification_text = "Rerun the analysis and compare this signal with the new run."
        confidence = "low"
        uncertainty = "Only anomaly evidence was available; the probable cause is not confirmed."
        rule_id = None
        rule_label = None
        category = None
        recommendation_id = None

    source_location = rec.get("source_location") if rec else None
    if not source_location:
        source_location = _source_location_from_items(items)
    if source_location:
        source_note = (
            "Source context was supplied in telemetry for this signal."
        )
    else:
        source_note = SOURCE_LOCATION_UNAVAILABLE

    evidence_lines = []
    seen_lines = set()
    for item in items or []:
        line = describe_evidence(item)
        if line and line not in seen_lines:
            seen_lines.add(line)
            evidence_lines.append(line)
        if len(evidence_lines) >= 3:
            break

    candidate = next(
        (item for item in (candidates or []) if item.get("service") == service),
        None,
    )
    return {
        "probable_cause": probable_cause,
        "why_suspected": why_suspected,
        "recommended_action": recommended_action,
        "rectification_steps": steps,
        "verification_steps": verification_steps,
        "verification": verification_text,
        "confidence": confidence,
        "uncertainty": uncertainty,
        "matched_rule_id": rule_id,
        "matched_rule_label": rule_label,
        "category": category,
        "recommendation_id": recommendation_id,
        "source_location": source_location,
        "source_location_note": source_note,
        "evidence_lines": evidence_lines,
        "related_candidate": {
            "rank": candidate.get("rank"),
            "score": candidate.get("score"),
            "explanation": candidate.get("explanation"),
        } if candidate else None,
    }


def build_detected_problems(evidence, recommendations=None, candidates=None):
    """Group actual anomaly observations and failure events into problems.

    Each problem also receives probable cause, evidence and rectification
    guidance from matched rules or linked service recommendations.
    """
    anomaly_groups = {}
    failure_groups = {}

    for item in evidence or []:
        if not isinstance(item, dict):
            continue
        service = item.get("service") or "unknown service"
        if item.get("evidence_type") == "anomaly":
            metric = item.get("metric") or item.get("name") or "unknown metric"
            anomaly_groups.setdefault((service, metric), []).append(item)
        elif item.get("evidence_type") in {"failure_event", "failure_log", "failure_trace"}:
            name = item.get("name") or item.get("metric") or "failure event"
            failure_groups.setdefault((service, name), []).append(item)

    problems = []

    for (service, metric), items in anomaly_groups.items():
        severities = [str(item.get("anomaly_severity") or "unknown") for item in items]
        max_severity = max(severities, key=lambda value: SEVERITY_ORDER.get(value, 0))
        scores = [
            float(item.get("severity_score"))
            for item in items
            if isinstance(item.get("severity_score"), (int, float))
        ]
        first_ts, last_ts = _first_last_timestamp(items)
        guidance = _problem_guidance(service, items, recommendations, candidates, metric)
        problems.append({
            **guidance,
            "problem_id": f"metric:{service}:{metric}",
            "kind": "anomaly_metric",
            "service": service,
            "metric": metric,
            "operation": next(
                (item.get("operation") or item.get("endpoint") for item in items
                 if item.get("operation") or item.get("endpoint")),
                None,
            ),
            "problem": f"Anomalous metric '{metric}' on {service}",
            "observation_count": len(items),
            "max_severity": max_severity,
            "max_severity_score": round(max(scores), 4) if scores else None,
            "first_observed_at": first_ts,
            "last_observed_at": last_ts,
            "trace_ids": sorted({
                str(item.get("trace_id")) for item in items if item.get("trace_id")
            }),
            "evidence_ids": _evidence_ids(items),
            "sample_evidence": describe_evidence(items[0]) if items else None,
        })

    for (service, name), items in failure_groups.items():
        first_ts, last_ts = _first_last_timestamp(items)
        statuses = sorted({
            str(item.get("status")).lower() for item in items if item.get("status")
        })
        guidance = _problem_guidance(service, items, recommendations, candidates, name)
        problems.append({
            **guidance,
            "problem_id": f"failure:{service}:{name}",
            "kind": "failure",
            "service": service,
            "metric": None,
            "operation": next(
                (item.get("operation") or item.get("endpoint") for item in items
                 if item.get("operation") or item.get("endpoint")),
                None,
            ),
            "problem": f"Failure evidence '{name}' on {service}",
            "observation_count": len(items),
            "max_severity": "high" if items else "unknown",
            "max_severity_score": None,
            "statuses": statuses,
            "first_observed_at": first_ts,
            "last_observed_at": last_ts,
            "trace_ids": sorted({
                str(item.get("trace_id")) for item in items if item.get("trace_id")
            }),
            "evidence_ids": _evidence_ids(items),
            "sample_evidence": describe_evidence(items[0]) if items else None,
        })

    problems.sort(
        key=lambda item: (
            SEVERITY_ORDER.get(item.get("max_severity"), 0),
            item.get("observation_count", 0),
        ),
        reverse=True,
    )
    return problems


def compute_incident_severity(anomalies, detected_problems, candidates, incident_status):
    if incident_status == "insufficient_baseline":
        return "unknown", "Baseline data is insufficient for a reliable severity classification."

    severities = [
        str(item.get("anomaly_severity") or "unknown")
        for item in (anomalies or [])
        if isinstance(item, dict)
    ]
    max_label = max(severities, key=lambda value: SEVERITY_ORDER.get(value, 0)) if severities else "unknown"
    critical_count = sum(1 for value in severities if value == "critical")
    failure_groups = sum(
        1 for item in (detected_problems or []) if item.get("kind") == "failure"
    )

    if not severities and not failure_groups:
        return "none", "No anomaly observations or failure events were detected in the incident telemetry."

    if max_label == "critical" and (failure_groups >= 1 or critical_count >= 2):
        severity = "critical"
    elif max_label in {"critical", "high"}:
        severity = "high"
    elif max_label == "medium":
        severity = "medium"
    elif max_label == "low":
        severity = "low"
    else:
        severity = "medium" if failure_groups else "unknown"

    basis = (
        f"Highest anomaly severity label: {max_label}; "
        f"critical anomaly observations: {critical_count}; "
        f"failure problem groups: {failure_groups}; "
        f"ranked candidates: {len(candidates or [])}."
    )
    return severity, basis


def build_source_context(evidence):
    locations = []
    seen = set()
    for item in evidence or []:
        if not isinstance(item, dict):
            continue
        context = diagnostic_context_from(item)
        if not context:
            continue
        key = tuple(sorted(context.items()))
        if key in seen:
            continue
        seen.add(key)
        locations.append({
            **context,
            "service": item.get("service"),
            "name": item.get("name") or item.get("metric"),
            "evidence_id": item.get("evidence_id"),
        })
        if len(locations) >= 12:
            break

    has_location = any(location.get("has_source_location") for location in locations)
    return {
        "available": has_location,
        "locations": locations,
        "note": (
            "Source context shown below was supplied by telemetry."
            if has_location
            else SOURCE_LOCATION_UNAVAILABLE
        ),
        "source_field_note": (
            "Source location fields are optional telemetry fields. RootIQ does not "
            "infer or invent file paths, line numbers or exceptions."
        ),
    }


def build_actionable_findings(
    application_id, candidates, recommendations, evidence, detected_problems,
    incident_status,
):
    findings = []
    candidate_by_service = {
        cause.get("service"): cause for cause in (candidates or [])
    }
    evidence_by_id = {
        item.get("evidence_id"): item for item in (evidence or [])
        if item.get("evidence_id")
    }

    recommendations = sorted(
        recommendations or [],
        key=lambda item: (
            -PRIORITY_ORDER.get(str(item.get("priority", "")).lower(), 0),
            0 if item.get("related_service") in candidate_by_service else 1,
        ),
    )

    for index, rec in enumerate(recommendations, start=1):
        service = rec.get("related_service")
        cause = candidate_by_service.get(service)
        source_location = rec.get("source_location")
        limitations = [
            rec.get("uncertainty") or "This is a probable explanation, not a confirmed root cause."
        ]
        if rec.get("limitations"):
            limitations.append(str(rec["limitations"]))
        if not source_location:
            limitations.append(SOURCE_LOCATION_UNAVAILABLE)

        findings.append({
            "finding_id": f"finding-{index:02d}",
            "rule_id": rec.get("rule_id"),
            "category": rec.get("category"),
            "problem_detected": rec.get("problem_description") or rec.get("action"),
            "affected_application": application_id,
            "affected_service": service,
            "affected_metric_or_operation": rec.get("related_operation") or "unspecified operation",
            "observed_evidence": list(rec.get("supporting_evidence") or []),
            "probable_root_cause": rec.get("probable_reason") or rec.get("reason"),
            "why_suspected": rec.get("why_suspected") or rec.get("reason"),
            "source_location": source_location,
            "source_location_status": "available" if source_location else "unavailable",
            "source_location_note": (
                "Source location supplied by telemetry."
                if source_location
                else SOURCE_LOCATION_UNAVAILABLE
            ),
            "recommended_corrective_action": rec.get("recommended_action") or rec.get("action"),
            "troubleshooting_steps": list(rec.get("troubleshooting_steps") or []),
            "verification_procedure": list(rec.get("verification_steps") or []),
            "diagnostic_limitations": limitations,
            "priority": rec.get("priority"),
            "confidence": rec.get("confidence"),
            "uncertainty": rec.get("uncertainty"),
            "evidence_ids": list(rec.get("evidence_ids") or []),
            "candidate_rank": cause.get("rank") if cause else None,
            "candidate_score": cause.get("score") if cause else None,
        })

    # If issues were detected but no candidate/recommendation covered them,
    # provide a limitation-focused finding grounded in the detected problems.
    if not findings and detected_problems:
        for index, problem in enumerate(detected_problems[:5], start=1):
            findings.append({
                "finding_id": f"finding-{index:02d}",
                "rule_id": "insufficient_evidence",
                "category": "insufficient_evidence",
                "problem_detected": problem.get("problem"),
                "affected_application": application_id,
                "affected_service": problem.get("service"),
                "affected_metric_or_operation": problem.get("metric") or problem.get("operation") or "unspecified operation",
                "observed_evidence": [
                    problem.get("sample_evidence")
                    or f"{problem.get('observation_count', 0)} observation(s) recorded."
                ],
                "probable_root_cause": "Insufficient evidence to identify a specific probable root cause.",
                "why_suspected": (
                    "Observations were flagged, but no service met the ranking threshold or "
                    "no specific failure evidence was collected."
                ),
                "source_location": None,
                "source_location_status": "unavailable",
                "source_location_note": SOURCE_LOCATION_UNAVAILABLE,
                "recommended_corrective_action": (
                    "Collect additional failure events, logs, exception details and trace data "
                    "for the affected service, then rerun the analysis."
                ),
                "troubleshooting_steps": [
                    "Review the flagged observations for the affected service and metric.",
                    "Check service logs and dependency health in the same time window.",
                    "Collect error status, message, exception type and trace IDs where available.",
                    "Rerun the analysis after adding the missing evidence.",
                ],
                "verification_procedure": [
                    "Rerun the analysis and compare the new evidence with this result.",
                ],
                "diagnostic_limitations": [
                    "Anomaly observations alone do not prove a root cause.",
                    SOURCE_LOCATION_UNAVAILABLE,
                ],
                "priority": "medium",
                "confidence": "low",
                "uncertainty": (
                    "Only anomaly observations were available; the probable cause remains unresolved."
                ),
                "evidence_ids": list(problem.get("evidence_ids") or []),
                "candidate_rank": None,
                "candidate_score": None,
            })

    return findings


def build_diagnostic_limitations(
    evidence, source_context, baseline_quality, dependency_graph,
    incident_status, has_candidates,
):
    limitations = [
        "Root-cause scores are relative heuristic rankings, not calibrated probabilities or proof of causation.",
        "Evidence is limited to the supplied telemetry. Missing evidence is not proof that a service is healthy.",
        "AI-generated explanation text (when available) explains structured findings and is not confirmed evidence.",
    ]

    if incident_status == "insufficient_baseline":
        limitations.append(
            "The baseline dataset is insufficient for reliable anomaly detection, so no root-cause ranking was produced."
        )
    elif incident_status == "no_anomalies_detected":
        limitations.append(
            "No anomaly observations or failure events were detected in the supplied incident telemetry."
        )
    elif not has_candidates:
        limitations.append(
            "No service met the evidence threshold for a ranked root-cause candidate."
        )

    baseline = baseline_quality or {}
    if baseline.get("status") in {"limited", "inadequate"}:
        limitations.append(
            f"Baseline quality is '{baseline.get('status')}' with {baseline.get('feature_rows')} feature row(s)."
        )
    for warning in (baseline.get("warnings") or [])[:2]:
        limitations.append(str(warning))

    graph = dependency_graph or {}
    for message in (graph.get("missing_information") or [])[:2]:
        limitations.append(str(message))

    trace_count = sum(1 for item in (evidence or []) if item.get("trace_id"))
    if evidence and trace_count == 0:
        limitations.append(
            "No trace IDs were present in the collected evidence, so trace correlation was not possible."
        )
    elif evidence and trace_count < len(evidence):
        limitations.append(
            f"Only {trace_count} of {len(evidence)} evidence item(s) include a trace ID; trace correlation is partial."
        )

    if not (source_context or {}).get("available"):
        limitations.append(SOURCE_LOCATION_UNAVAILABLE)

    return limitations
