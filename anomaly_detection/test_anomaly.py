
import sys
import json
from pathlib import Path

# Add project folders to Python path
project_root = Path(__file__).resolve().parent.parent

sys.path.append(str(project_root / "preprocessing"))

from preprocessor import preprocess_telemetry

from isolation_forest import AnomalyDetector


# Locate datasets
data_folder = (
    project_root
    / "platform_backend"
    / "sample_data"
)

normal_file = data_folder / "saferoute_normal_telemetry.json"
abnormal_file = data_folder / "saferoute_abnormal_telemetry.json"


# Load normal dataset
with open(normal_file, "r", encoding="utf-8") as file:
    normal_data = json.load(file)

normal_records = (
    normal_data if isinstance(normal_data, list)
    else normal_data["records"]
)


# Load abnormal dataset
with open(abnormal_file, "r", encoding="utf-8") as file:
    abnormal_data = json.load(file)

abnormal_records = (
    abnormal_data if isinstance(abnormal_data, list)
    else abnormal_data["records"]
)


# Preprocess datasets
normal_result = preprocess_telemetry(normal_records)
abnormal_result = preprocess_telemetry(abnormal_records)


# Extract features
normal_features = normal_result["features"]
abnormal_features = abnormal_result["features"]


print("Normal feature rows:", len(normal_features))
print("Abnormal feature rows:", len(abnormal_features))


# Train and predict
detector = AnomalyDetector(contamination=0.10)

detector.fit(normal_features)

predictions = detector.predict(abnormal_features)


# Display results
print("\nAnomaly Detection Results")
print("-------------------------")

print("Total observations:", len(predictions))

print(
    "Detected anomalies:",
    predictions["is_anomaly"].sum()
)

print(
    "Detected normal observations:",
    (~predictions["is_anomaly"]).sum()
)

print("\nTop suspected anomalies:")

print(
    predictions[
        [
            "service",
            "name",
            "mean",
            "anomaly_score",
            "is_anomaly"
        ]
    ]
    .sort_values("anomaly_score")
    .head(10)
    .to_string(index=False)
)
