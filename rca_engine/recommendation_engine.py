import re

from .diagnostic_rules import (
    DIAGNOSTIC_RULES,
    RULES_BY_ID,
    SOURCE_LOCATION_UNAVAILABLE,
    describe_evidence,
    diagnostic_context_from,
    operation_from,
    rule_matches,
)


class RecommendationEngine:
    """Rule-based diagnostic and remediation recommendations.

    Each recommendation is built from reusable diagnostic rules and actual
    evidence items. When no rule matches, a generic investigation recommendation
    is returned and clearly labelled as generic.
    """

    @staticmethod
    def _slug(value):
        text = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(value or "service")).strip("-")
        return text.lower() or "service"

    @staticmethod
    def _unique(items):
        seen = set()
        result = []
        for item in items:
            if item in (None, ""):
                continue
            if item in seen:
                continue
            seen.add(item)
            result.append(item)
        return result

    @staticmethod
    def _confidence(items, evidence_count, rule):
        failure_like = sum(
            1 for item in items
            if item.get("evidence_type") in {"failure_event", "failure_log", "failure_trace"}
        )
        if rule.get("generic"):
            return "low"
        if failure_like >= 2 or (failure_like >= 1 and evidence_count >= 1):
            return "medium" if failure_like < 2 else "high"
        if evidence_count >= 2:
            return "medium"
        return "low"

    @staticmethod
    def _source_location(items):
        locations = []
        seen = set()
        for item in items:
            context = diagnostic_context_from(item)
            if not context or not context.get("has_source_location"):
                continue
            key = tuple(sorted(context.items()))
            if key in seen:
                continue
            seen.add(key)
            locations.append(context)
        return locations[0] if locations else None

    def _build_from_rule(self, rule, service, items):
        template_values = {"service": service}
        operation_values = [
            operation_from(item) for item in items if operation_from(item)
        ]
        operations = sorted(set(operation_values))
        operation_label = ", ".join(operations[:3]) if operations else "unspecified operation"
        template_values["operation"] = operation_label

        def render(template):
            return str(template).format(**template_values)

        supporting = self._unique(describe_evidence(item) for item in items)
        evidence_ids = sorted({
            item.get("evidence_id") for item in items if item.get("evidence_id")
        })
        source_location = self._source_location(items)
        confidence = self._confidence(items, len(items), rule)
        uncertainty = (
            f"Probable explanation based on {len(items)} collected evidence item(s). "
            "This is not a confirmed root cause. "
            + (
                "A source location was supplied in telemetry."
                if source_location
                else SOURCE_LOCATION_UNAVAILABLE
            )
        )

        rule_id = rule["id"]
        return {
            "recommendation_id": f"rec-{self._slug(service)}-{rule_id}",
            "rule_id": rule_id,
            "category": rule["category"],
            "label": rule["label"],
            "related_service": service,
            "related_operation": operation_label,
            "problem_description": render(rule["problem"]),
            "probable_reason": render(rule["probable_reason"]),
            "why_suspected": render(rule["why"]),
            "supporting_evidence": supporting[:8],
            "evidence_ids": evidence_ids,
            "evidence_count": len(items),
            "priority": rule["priority"],
            "recommended_action": render(rule["action"]),
            "action": render(rule["action"]),
            "troubleshooting_steps": list(rule["troubleshooting_steps"]),
            "verification_steps": list(rule["verification_steps"]),
            "verification": render(rule["verification"]),
            "source_location": source_location,
            "source_location_note": (
                "Source context supplied by telemetry."
                if source_location
                else SOURCE_LOCATION_UNAVAILABLE
            ),
            "confidence": confidence,
            "uncertainty": uncertainty,
            "reason": render(rule["probable_reason"]),
            "limitations": rule.get("limitations"),
        }

    def _generic_recommendation(self, service, cause, evidence_for_service):
        evidence_ids = sorted({
            item.get("evidence_id")
            for item in evidence_for_service
            if item.get("evidence_id")
        })
        supporting = self._unique(
            describe_evidence(item) for item in evidence_for_service
        )
        if not supporting:
            supporting = self._unique(
                str(item) for item in (cause.get("supporting_evidence") or [])
            )
        if not supporting:
            supporting = [
                f"Service {service} was ranked as a probable root-cause candidate from the collected evidence."
            ]
        source_location = self._source_location(evidence_for_service)
        priority = "medium" if cause.get("rank", 1) == 1 else "low"
        return {
            "recommendation_id": f"rec-{self._slug(service)}-generic",
            "rule_id": "generic_investigation",
            "category": "generic_investigation",
            "label": "Generic service investigation",
            "related_service": service,
            "related_operation": "unspecified operation",
            "problem_description": (
                f"{service} was ranked as a probable root-cause candidate."
            ),
            "probable_reason": (
                f"{service} showed the strongest combined anomaly and failure evidence, "
                "but no specific diagnostic rule matched the collected evidence."
            ),
            "why_suspected": cause.get("explanation")
            or "The candidate was selected by the evidence ranking engine.",
            "supporting_evidence": supporting[:8],
            "evidence_ids": evidence_ids,
            "evidence_count": len(evidence_for_service),
            "priority": priority,
            "recommended_action": (
                f"Investigate logs, metrics and dependency behaviour for {service} "
                "around the incident timeline, then collect more specific failure evidence."
            ),
            "action": (
                f"Investigate logs, metrics and dependency behaviour for {service} "
                "around the incident timeline, then collect more specific failure evidence."
            ),
            "troubleshooting_steps": [
                f"Compare {service} metrics with its baseline around the earliest abnormal timestamp.",
                f"Inspect logs and failure events for {service} in the same time window.",
                f"Check dependencies in the dependency graph that may affect {service}.",
                "Collect missing telemetry such as error messages, exception types or trace IDs.",
                "Re-run the analysis with the additional evidence before applying a fix.",
            ],
            "verification_steps": [
                f"Re-run the affected operation served by {service} and record the result.",
                "Run the RootIQ analysis again and compare the new observations with this run.",
                "Confirm the previously abnormal signals are no longer flagged before closing the incident.",
            ],
            "verification": (
                f"Re-run the affected operation served by {service}, then rerun the "
                "analysis and compare the new observations with this run."
            ),
            "source_location": source_location,
            "source_location_note": (
                "Source context supplied by telemetry."
                if source_location
                else SOURCE_LOCATION_UNAVAILABLE
            ),
            "confidence": "low",
            "uncertainty": (
                "This is a generic investigation lead because no specific diagnostic rule matched. "
                "It is not a confirmed root cause. " + SOURCE_LOCATION_UNAVAILABLE
            ),
            "reason": (
                "The service was ranked as a probable root-cause candidate, but no "
                "specific recommendation rule matched."
            ),
            "limitations": (
                "Additional telemetry is needed to identify the precise failure category."
            ),
        }

    def _dependency_recommendations(self, evidence, causes, context):
        result = []
        graph_details = context.get("dependency_graph") or {}
        dependencies = graph_details.get("dependencies") or []
        if not dependencies:
            return result

        evidence_by_service = {}
        for item in evidence:
            service = item.get("service")
            if service:
                evidence_by_service.setdefault(service, []).append(item)

        candidate_order = {
            cause.get("service"): cause.get("rank", index + 1)
            for index, cause in enumerate(causes)
        }
        covered = set()
        for edge in dependencies:
            source = edge.get("source")
            target = edge.get("target")
            if not source or not target:
                continue
            source_items = evidence_by_service.get(source, [])
            target_items = evidence_by_service.get(target, [])
            if not source_items or not target_items:
                continue
            if source not in candidate_order or source in covered:
                continue
            covered.add(source)
            evidence_ids = sorted({
                item.get("evidence_id")
                for item in source_items + target_items
                if item.get("evidence_id")
            })
            relationship = ", ".join(edge.get("evidence_types") or []) or "dependency"
            supporting = [
                f"Dependency edge {source} -> {target} is recorded with provenance: {relationship}.",
                f"{target} has {len(target_items)} collected evidence item(s) in this incident.",
                f"{source} has {len(source_items)} collected evidence item(s) in this incident.",
            ]
            source_location = self._source_location(source_items)
            result.append({
                "recommendation_id": f"rec-{self._slug(source)}-service_dependency_failure",
                "rule_id": "service_dependency_failure",
                "category": "service_dependency_failure",
                "label": "Service dependency failure",
                "related_service": source,
                "related_operation": f"dependency {target}",
                "problem_description": (
                    f"{source} has abnormal telemetry while its dependency {target} also shows abnormal evidence."
                ),
                "probable_reason": (
                    f"A failure in dependency {target} may be propagating to caller {source}."
                ),
                "why_suspected": (
                    f"The dependency graph links {source} to {target}, and both services "
                    "have evidence in the same incident window. Ordering alone does not prove causation."
                ),
                "supporting_evidence": supporting,
                "evidence_ids": evidence_ids,
                "evidence_count": len(source_items) + len(target_items),
                "priority": "medium",
                "recommended_action": (
                    f"Verify the health of {target} first, then confirm whether failures in "
                    f"{source} stop when {target} recovers."
                ),
                "action": (
                    f"Verify the health of {target} first, then confirm whether failures in "
                    f"{source} stop when {target} recovers."
                ),
                "troubleshooting_steps": [
                    f"Inspect failure evidence on dependency {target} first.",
                    f"Trace requests from {source} to {target} when trace IDs are available.",
                    f"Confirm the recorded relationship ({relationship}) matches the deployed architecture.",
                    f"Check whether {source} errors occur only when calls to {target} fail or slow down.",
                    f"Fix or isolate {target}, then retry the affected operation in {source}.",
                ],
                "verification_steps": [
                    f"Confirm {target} is healthy and responding normally.",
                    f"Run the affected operation through {source} and check that it succeeds.",
                    "Rerun the analysis and compare evidence for both services with this run.",
                ],
                "verification": (
                    f"Confirm {target} is healthy, then retry the affected operation through {source} "
                    "and rerun the analysis."
                ),
                "source_location": source_location,
                "source_location_note": (
                    "Source context supplied by telemetry."
                    if source_location
                    else SOURCE_LOCATION_UNAVAILABLE
                ),
                "confidence": "medium",
                "uncertainty": (
                    "Both services have evidence and a recorded dependency relationship. "
                    "This is a probable dependency failure, not proof of causation."
                ),
                "reason": f"{source} has a recorded dependency on affected service {target}.",
                "limitations": (
                    "Dependency edges may be declared or observed from limited traces. "
                    "Confirm the actual call path in the live system."
                ),
            })
        return result

    def _missing_telemetry_recommendation(self, context):
        baseline = context.get("baseline_quality") or {}
        graph = context.get("dependency_graph") or {}
        status = baseline.get("status")
        warnings = baseline.get("warnings") or []
        graph_missing = graph.get("missing_information") or []
        incident_status = context.get("incident_status")

        evidence_lines = []
        if status in {"inadequate", "limited"}:
            rows = baseline.get("feature_rows")
            evidence_lines.append(
                f"Baseline quality status is '{status}' with {rows} feature row(s)."
            )
        for warning in warnings[:3]:
            evidence_lines.append(str(warning))
        for message in graph_missing[:2]:
            evidence_lines.append(str(message))
        if incident_status == "no_anomalies_detected":
            evidence_lines.append(
                "No anomaly observations or failure events were detected in the supplied incident telemetry."
            )

        if not evidence_lines:
            return None

        return {
            "recommendation_id": "rec-telemetry-missing_telemetry",
            "rule_id": "missing_telemetry",
            "category": "missing_telemetry",
            "label": "Missing or limited telemetry",
            "related_service": "telemetry",
            "related_operation": "baseline, trace or failure telemetry",
            "problem_description": "Telemetry coverage is insufficient or incomplete for a reliable diagnosis.",
            "probable_reason": (
                "The analysis has limited baseline data or missing dependency/trace context, "
                "so confidence in the diagnosis is reduced."
            ),
            "why_suspected": "The analysis metadata reported limited or missing telemetry coverage.",
            "supporting_evidence": evidence_lines[:6],
            "evidence_ids": [],
            "evidence_count": len(evidence_lines),
            "priority": "medium",
            "recommended_action": (
                "Collect more baseline and incident telemetry, including failure logs, trace IDs, "
                "span IDs and dependency declarations."
            ),
            "action": (
                "Collect more baseline and incident telemetry, including failure logs, trace IDs, "
                "span IDs and dependency declarations."
            ),
            "troubleshooting_steps": [
                "Verify that metric, event, log and trace records are reaching the ingestion endpoint.",
                "Check that baseline telemetry covers a healthy period for every affected service and metric.",
                "Add span_id and parent_span_id to trace records so observed dependencies can be derived.",
                "Include failure status, error message and exception type where available.",
                "Re-run the analysis after telemetry coverage improves.",
            ],
            "verification_steps": [
                "Confirm the baseline quality status improves after collecting more baseline data.",
                "Run the analysis again and compare anomaly and dependency coverage with this run.",
            ],
            "verification": (
                "Confirm baseline quality and trace coverage improve, then rerun the analysis "
                "and compare its output with this run."
            ),
            "source_location": None,
            "source_location_note": SOURCE_LOCATION_UNAVAILABLE,
            "confidence": "medium",
            "uncertainty": (
                "This recommendation is based on telemetry coverage metadata, not on a specific failure."
            ),
            "reason": "Telemetry coverage was reported as limited or incomplete.",
            "limitations": "Collecting more telemetry is required before a precise diagnosis can be made.",
        }

    def generate(self, evidence, probable_root_causes, context=None):
        context = context or {}
        causes = probable_root_causes or []
        evidence = [item for item in (evidence or []) if isinstance(item, dict)]

        grouped = {}
        for item in evidence:
            service = item.get("service") or "unknown"
            for rule in DIAGNOSTIC_RULES:
                if not rule_matches(item, rule):
                    continue
                grouped.setdefault((service, rule["id"]), []).append(item)

        recommendations = []
        seen = set()
        specific_services = set()
        generic_services = set()

        for rule in DIAGNOSTIC_RULES:
            rule_id = rule["id"]
            services = sorted(
                service for (service, matched_rule) in grouped
                if matched_rule == rule_id
            )
            for service in services:
                items = grouped.get((service, rule_id), [])
                if len(items) < rule.get("min_matches", 1):
                    continue
                if rule.get("generic") and service in specific_services:
                    continue
                key = (service, rule_id)
                if key in seen:
                    continue
                seen.add(key)
                if rule.get("generic"):
                    generic_services.add(service)
                else:
                    specific_services.add(service)
                recommendations.append(self._build_from_rule(rule, service, items))

        covered = {item["related_service"] for item in recommendations}

        dependency_items = self._dependency_recommendations(evidence, causes, context)
        for rec in dependency_items:
            key = (rec["related_service"], rec["rule_id"])
            if key in seen:
                continue
            seen.add(key)
            covered.add(rec["related_service"])
            recommendations.append(rec)

        missing = self._missing_telemetry_recommendation(context)
        if missing is not None:
            recommendations.append(missing)
            covered.add("telemetry")

        # Generic investigation lead for ranked candidates that no rule covered.
        evidence_by_service = {}
        for item in evidence:
            service = item.get("service")
            if service:
                evidence_by_service.setdefault(service, []).append(item)

        for cause in causes[:2]:
            service = cause.get("service", "unknown")
            if service in covered:
                continue
            recommendations.append(
                self._generic_recommendation(
                    service, cause, evidence_by_service.get(service, [])
                )
            )
            covered.add(service)

        return recommendations
