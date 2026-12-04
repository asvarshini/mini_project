
import json
from pathlib import Path

from rca_pipeline import run_rca


PROJECT_ROOT = Path(__file__).resolve().parent.parent

sample_path = (
    PROJECT_ROOT
    / "platform_backend"
    / "sample_data"
)


def load_records(filename):

    with open(
        sample_path / filename,
        "r",
        encoding="utf-8"
    ) as file:

        data = json.load(file)

    if isinstance(data, dict):
        return data["records"]

    return data


normal_records = load_records(
    "saferoute_normal_telemetry.json"
)

abnormal_records = load_records(
    "saferoute_abnormal_telemetry.json"
)

print("Normal records:", len(normal_records))
print("Incoming records:", len(abnormal_records))


diagnosis = run_rca(
    telemetry_records=abnormal_records,
    normal_baseline_records=normal_records
)


print("\n========== ROOTIQ RCA DIAGNOSIS ==========")

print("Application ID:", diagnosis["application_id"])
print("Incident status:", diagnosis["incident_status"])
print("Summary:", diagnosis["summary"])

print("Affected services:", diagnosis["affected_services"])
print("Evidence count:", diagnosis["evidence_count"])

print("First failure:", diagnosis["first_failure"])
print("Last failure:", diagnosis["last_failure"])


print("\n========== PROBABLE ROOT CAUSES ==========")

for cause in diagnosis["probable_root_causes"]:

    print("\nRank:", cause["rank"])
    print("Service:", cause["service"])
    print("Score:", cause["score"])
    print("Reasons:", cause["reasons"])


print("\n========== RECOMMENDATIONS ==========")

for index, recommendation in enumerate(
    diagnosis.get("recommendations", []), start=1
):

    print(f"\nRecommendation {index}")
    print("Service:", recommendation["related_service"])
    print("Priority:", recommendation["priority"])
    print("Action:", recommendation["action"])
    print("Reason:", recommendation["reason"])
    print("Evidence:", recommendation["supporting_evidence"])


print("\n========== PIPELINE METADATA ==========")

print(json.dumps(
    diagnosis["pipeline_metadata"],
    indent=4
))


output_path = (
    Path(__file__).resolve().parent
    / "rca_result.json"
)

with open(
    output_path,
    "w",
    encoding="utf-8"
) as file:

    json.dump(
        diagnosis,
        file,
        indent=4,
        default=str
    )

print("\nRCA results exported successfully.")
print("\nRCA pipeline test completed.")

print("\n========== EDGE CASE TESTS ==========")


def run_edge_test(test_name, telemetry, baseline):

    try:
        run_rca(
            telemetry_records=telemetry,
            normal_baseline_records=baseline
        )

        print(f"PASS: {test_name} — pipeline handled input.")

    except (ValueError, KeyError) as error:

        print(f"PASS: {test_name} — {error}")

    except Exception as error:

        print(f"FAIL: {test_name} — {type(error).__name__}: {error}")


run_edge_test(
    "Empty incoming telemetry",
    [],
    normal_records
)

run_edge_test(
    "Empty normal baseline",
    abnormal_records,
    []
)

print("\n========== AI-GENERATED EXPLANATION ==========")

ai_result = diagnosis.get("ai_explanation", {})

print("Status:", ai_result.get("status"))

if ai_result.get("status") == "success":
    print("\n", ai_result.get("explanation"))
else:
    print("Message:", ai_result.get("message"))
