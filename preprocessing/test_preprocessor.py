
import json
from pathlib import Path

from preprocessor import preprocess_telemetry


project_folder = Path(__file__).resolve().parent.parent

data_folder = (
    project_folder
    / "platform_backend"
    / "sample_data"
)

json_files = list(data_folder.glob("*.json"))

if not json_files:
    print("No JSON files found!")
    exit()


for file_path in json_files:

    print("\n" + "=" * 50)
    print("Testing:", file_path.name)
    print("=" * 50)

    with open(file_path, "r", encoding="utf-8") as file:
        data = json.load(file)

    # Support both JSON structures
    if isinstance(data, list):
        records = data
    elif isinstance(data, dict):
        records = data.get("records", [])
    else:
        print("Unsupported JSON structure!")
        continue

    print("Loaded records:", len(records))

    result = preprocess_telemetry(records)

    print("Total records:", len(result["all_records"]))
    print("Metric records:", len(result["metrics"]))
    print("Event records:", len(result["events"]))

    print("\nAggregated metrics:")
    print(result["aggregated_metrics"].head())

    print("\nExtracted features:")
    print(result["features"].head())

    print("\nUnique trace IDs:",
          len(result["trace_correlations"]))

    print("\nPreprocessing successful!")
