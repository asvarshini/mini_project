
class RecommendationEngine:

    RULES = [
        {
            "keywords": ["provider_timeout"],
            "action": (
                "Investigate external provider response delays. "
                "Review timeout configurations, retry policies "
                "and provider availability."
            ),
            "reason": "Provider timeout evidence was detected.",
            "priority": "high",
            "evidence": "provider_timeout"
        },
        {
            "keywords": ["hotel_search_duration"],
            "action": (
                "Examine search latency trends and investigate "
                "slow responses from the service."
            ),
            "reason": "Abnormal search duration metrics were detected.",
            "priority": "high",
            "evidence": "hotel_search_duration"
        },
        {
            "keywords": ["database_query_timeout"],
            "action": (
                "Investigate slow queries, execution time and "
                "database connection-pool usage."
            ),
            "reason": "Database query timeout evidence was detected.",
            "priority": "high",
            "evidence": "database_query_timeout"
        }
    ]

    def generate(self, evidence, probable_root_causes):

        recommendations = []
        seen = set()

        for item in evidence:

            if not isinstance(item, dict):
                continue

            service = item.get("service", "unknown")

            searchable_text = " ".join(
                str(item.get(key, ""))
                for key in (
                    "evidence_type",
                    "metric",
                    "name",
                    "message",
                    "status",
                    "attributes"
                )
            ).lower()

            for rule in self.RULES:

                if not any(
                    keyword in searchable_text
                    for keyword in rule["keywords"]
                ):
                    continue

                unique_key = (service, rule["evidence"])

                if unique_key in seen:
                    continue

                seen.add(unique_key)

                recommendations.append({
                    "related_service": service,
                    "priority": rule["priority"],
                    "action": rule["action"],
                    "reason": rule["reason"],
                    "supporting_evidence": [rule["evidence"]]
                })

        # Generic recommendation when no specific rule matches
        if not recommendations and probable_root_causes:

            top_cause = probable_root_causes[0]
            service = top_cause.get("service", "unknown")

            recommendations.append({
                "related_service": service,
                "priority": "medium",
                "action": (
                    f"Investigate logs, metrics and dependency "
                    f"behaviour for {service} around the incident timeline."
                ),
                "reason": (
                    "The service was ranked as a probable root-cause "
                    "candidate, but no specific recommendation rule matched."
                ),
                "supporting_evidence": [
                    "Probable root-cause ranking"
                ]
            })

        return recommendations
