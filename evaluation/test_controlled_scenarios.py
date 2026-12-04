
import sys
import random
import time
from pathlib import Path

import pandas as pd

# Locate project folders
project_root = Path(__file__).resolve().parent.parent

sys.path.append(
    str(project_root / "anomaly_detection")
)

from isolation_forest import AnomalyDetector
from evaluate_anomalies import evaluate_anomalies


random.seed(42)


# -----------------------------------------
# 1. GENERATE NORMAL BASELINE FEATURES
# -----------------------------------------

def generate_normal_features(number_of_samples):

    rows = []

    for i in range(number_of_samples):

        latency = random.uniform(0.35, 0.65)

        rows.append({
            "application_id": "rootiq-test",
            "service": "serpapi",
            "name": "hotel_search_duration",
            "timestamp": pd.Timestamp("2026-12-04T08:00:00Z")
                         + pd.Timedelta(minutes=i),
            "mean": latency,
            "min": latency - 0.05,
            "max": latency + 0.05,
            "std": random.uniform(0.01, 0.04),
            "count": 5,
            "hour": 8,
            "minute": i % 60
        })

    return pd.DataFrame(rows)


# -----------------------------------------
# 2. GENERATE CONTROLLED TEST SCENARIOS
# -----------------------------------------

def generate_test_scenarios():

    rows = []
    ground_truth = []

    # Normal observations: label 0
    for i in range(15):

        latency = random.uniform(0.35, 0.65)

        rows.append({
            "application_id": "rootiq-test",
            "service": "serpapi",
            "name": "hotel_search_duration",
            "timestamp": pd.Timestamp("2026-12-04T09:00:00Z")
                         + pd.Timedelta(minutes=i),
            "mean": latency,
            "min": latency - 0.05,
            "max": latency + 0.05,
            "std": random.uniform(0.01, 0.04),
            "count": 5,
            "hour": 9,
            "minute": i
        })

        ground_truth.append(0)

    # Injected latency failures: label 1
    failure_latencies = [5.5, 6.5, 7.5]

    for i, latency in enumerate(failure_latencies):

        rows.append({
            "application_id": "rootiq-test",
            "service": "serpapi",
            "name": "hotel_search_duration",
            "timestamp": pd.Timestamp("2026-12-04T09:20:00Z")
                         + pd.Timedelta(minutes=i),
            "mean": latency,
            "min": latency - 0.2,
            "max": latency + 0.2,
            "std": 0.15,
            "count": 5,
            "hour": 9,
            "minute": 20 + i
        })

        ground_truth.append(1)

    return pd.DataFrame(rows), ground_truth


# -----------------------------------------
# 3. TRAIN MODEL ON NORMAL BASELINE
# -----------------------------------------

training_features = generate_normal_features(60)

test_features, ground_truth = generate_test_scenarios()

print("Training observations:", len(training_features))
print("Testing observations:", len(test_features))
print("Known injected failures:", sum(ground_truth))


detector = AnomalyDetector(contamination=0.15)

detector.fit(training_features)


# -----------------------------------------
# 4. DETECT ANOMALIES
# -----------------------------------------

start_time = time.perf_counter()

predictions = detector.predict(test_features)

end_time = time.perf_counter()

detection_latency = (end_time - start_time) * 1000


# -----------------------------------------
# 5. EVALUATE RESULTS
# -----------------------------------------

results = evaluate_anomalies(
    predictions,
    ground_truth
)

print("\n========== EVALUATION RESULTS ==========")

for metric, value in results.items():
    print(f"{metric}: {value}")


print("\nDetection latency:", round(detection_latency, 3), "ms")


# -----------------------------------------
# 6. DISPLAY DETECTION DETAILS
# -----------------------------------------

display_columns = [
    "service",
    "name",
    "mean",
    "anomaly_score",
    "is_anomaly"
]

print("\n========== DETECTION DETAILS ==========")

print(
    predictions[display_columns].to_string(index=False)
)
