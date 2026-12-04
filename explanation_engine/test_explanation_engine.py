
from explanation_engine import ExplanationEngine


sample_diagnosis = {
    "incident_status": "evidence_found",
    "summary": "Abnormal behaviour detected in multiple services.",
    "affected_services": ["serpapi", "database"],
    "evidence_count": 3,
    "evidence": [
        {
            "type": "anomaly",
            "service": "serpapi",
            "metric": "hotel_search_duration"
        },
        {
            "type": "failure_event",
            "service": "serpapi",
            "name": "timeout"
        }
    ],
    "timeline": [],
    "first_failure": "2026-12-04T10:00:00",
    "last_failure": "2026-12-04T10:05:00",
    "probable_root_causes": [
        {
            "rank": 1,
            "service": "serpapi",
            "score": 100.0,
            "reasons": [
                "High anomaly severity",
                "Failure evidence found"
            ]
        }
    ],
    "confidence_note": (
        "Rankings indicate probable causes, not confirmed causes."
    )
}


if __name__ == "__main__":

    engine = ExplanationEngine()

    result = engine.explain(sample_diagnosis)

    print("\n========== ROOTIQ EXPLANATION ENGINE ==========")
    print("Status:", result["status"])

    if result["explanation"]:
        print("\nAI Explanation:\n")
        print(result["explanation"])
    else:
        print("Message:", result.get("message"))
