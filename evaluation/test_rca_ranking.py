import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import networkx as nx

from pathlib import Path
import sys

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "rca_engine")
)

from rca_engine.root_cause_ranker import RootCauseRanker


def run_evaluation():

    ranker = RootCauseRanker()

    scenarios = [
        {
            "name": "Provider timeout",
            "actual": "serpapi",
            "evidence": [
                {
                    "evidence_type": "failure_event",
                    "service": "serpapi",
                    "name": "provider_timeout",
                    "status": "",
                    "timestamp": "2026-12-01T10:00:00Z"
                },
                {
                    "evidence_type": "anomaly",
                    "service": "backend",
                    "metric": "api_response_time",
                    "anomaly_score": -0.15,
                    "timestamp": "2026-12-01T10:01:00Z"
                }
            ]
        },
        {
            "name": "Database timeout",
            "actual": "database",
            "evidence": [
                {
                    "evidence_type": "failure_event",
                    "service": "database",
                    "name": "database_query_timeout",
                    "status": "",
                    "timestamp": "2026-12-01T11:00:00Z"
                },
                {
                    "evidence_type": "anomaly",
                    "service": "backend",
                    "metric": "api_response_time",
                    "anomaly_score": -0.12,
                    "timestamp": "2026-12-01T11:01:00Z"
                }
            ]
        },
        {
            "name": "Weather provider timeout",
            "actual": "weather",
            "evidence": [
                {
                    "evidence_type": "failure_event",
                    "service": "weather",
                    "name": "provider_timeout",
                    "status": "",
                    "timestamp": "2026-12-01T12:00:00Z"
                },
                {
                    "evidence_type": "anomaly",
                    "service": "backend",
                    "metric": "api_response_time",
                    "anomaly_score": -0.10,
                    "timestamp": "2026-12-01T12:01:00Z"
                }
            ]
        }
    ]

    graph = nx.DiGraph()
    graph.add_edge("backend", "serpapi")
    graph.add_edge("backend", "database")
    graph.add_edge("backend", "weather")

    top1 = 0
    top3 = 0

    print("\n========== CONTROLLED RCA EVALUATION ==========\n")

    for scenario in scenarios:

        predictions = ranker.rank(
            scenario["evidence"],
            graph
        )

        ranked_services = [
            item["service"] for item in predictions
        ]

        actual = scenario["actual"]

        if ranked_services and ranked_services[0] == actual:
            top1 += 1

        if actual in ranked_services[:3]:
            top3 += 1

        print("Scenario:", scenario["name"])
        print("Actual root cause:", actual)
        print("Predicted ranking:", ranked_services)
        print("Correct Top-1:", bool(
            ranked_services and ranked_services[0] == actual
        ))
        print("Correct Top-3:", actual in ranked_services[:3])
        print("-" * 45)

    total = len(scenarios)

    print("\n========== FINAL METRICS ==========")
    print("Total scenarios:", total)
    print("Top-1 accuracy:", round(top1 / total * 100, 2), "%")
    print("Top-3 accuracy:", round(top3 / total * 100, 2), "%")


if __name__ == "__main__":
    run_evaluation()
