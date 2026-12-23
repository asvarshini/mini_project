
import pandas as pd
from datetime import datetime, timezone

# --------------------------------------------------
# 1. TIMESTAMP NORMALIZATION
# --------------------------------------------------

def normalize_timestamp(timestamp):
    """Convert a timestamp into UTC."""
    return pd.to_datetime(timestamp, utc=True, errors="coerce")


# --------------------------------------------------
# 2. LOAD AND VALIDATE TELEMETRY
# --------------------------------------------------

def validate_telemetry(telemetry_records):
    """
    Validate telemetry records and convert them into
    a Pandas DataFrame.
    """

    if not isinstance(telemetry_records, list):
        raise TypeError("Telemetry records must be a list.")

    if not telemetry_records:
        raise ValueError("Telemetry records cannot be empty.")

    required_fields = [
        "application_id",
        "service",
        "signal_type",
        "name",
        "timestamp",
        "value"
    ]

    for index, record in enumerate(telemetry_records):
        if not isinstance(record, dict):
            raise TypeError(f"Record {index} must be a dictionary.")

        missing_fields = [
            field for field in required_fields
            if field not in record
        ]

        if missing_fields:
            raise ValueError(
                f"Record {index} is missing fields: {missing_fields}"
            )

    df = pd.DataFrame(telemetry_records)

    df["timestamp"] = df["timestamp"].apply(normalize_timestamp)

    if df["timestamp"].isna().any():
        raise ValueError("Invalid timestamps found in telemetry.")

    df["value"] = pd.to_numeric(df["value"], errors="coerce")

    return df


# --------------------------------------------------
# 3. STRUCTURED RECORD PARSING
# --------------------------------------------------

def parse_telemetry(telemetry_records):
    """
    Separate metric and event records while preserving
    the original telemetry information.
    """

    df = validate_telemetry(telemetry_records)

    metrics = df[df["signal_type"] == "metric"].copy()
    events = df[df["signal_type"] == "event"].copy()

    return {
        "all_records": df,
        "metrics": metrics,
        "events": events
    }


# --------------------------------------------------
# 4. METRIC WINDOW AGGREGATION
# --------------------------------------------------


def aggregate_metrics(metrics, window="1min"):
    """
    Aggregate metric values for each service and metric
    within fixed time windows.
    """

    if metrics.empty:
        return pd.DataFrame()

    indexed = metrics.set_index("timestamp")
    value_grouped = indexed.groupby(["application_id", "service", "name"])["value"]

    aggregated = (
        value_grouped
        .resample(window)
        .agg(["mean", "min", "max", "std", "count"])
    )

    # Preserve a representative trace ID for each window so trace correlation
    # analysis can relate the aggregated observation back to a request.
    if "trace_id" in indexed.columns:
        trace_series = (
            indexed.groupby(["application_id", "service", "name"])["trace_id"]
            .resample(window)
            .first()
        )
        if trace_series.index.equals(aggregated.index):
            aggregated["trace_id"] = trace_series

    aggregated = aggregated.reset_index()

    # Remove empty time windows
    aggregated = aggregated[aggregated["count"] > 0].copy()

    # Replace missing standard deviation for single observations
    aggregated["std"] = aggregated["std"].fillna(0)

    return aggregated


# --------------------------------------------------
# 5. FEATURE EXTRACTION
# --------------------------------------------------

def extract_features(aggregated_metrics):
    """
    Prepare numerical features for anomaly detection.
    """

    if aggregated_metrics.empty:
        return pd.DataFrame()

    features = aggregated_metrics.copy()

    features["hour"] = (
        features["timestamp"].dt.hour
    )

    features["minute"] = (
        features["timestamp"].dt.minute
    )

    feature_columns = [
        "mean",
        "min",
        "max",
        "std",
        "count",
        "hour",
        "minute"
    ]

    base_columns = [
        "application_id",
        "service",
        "name",
        "timestamp",
    ]
    if "trace_id" in features.columns:
        base_columns.append("trace_id")

    return features[base_columns + feature_columns]


# --------------------------------------------------
# 6. TRACE CORRELATION
# --------------------------------------------------

def correlate_traces(telemetry_records):
    """
    Group records that share the same trace ID.
    This helps identify related events across services.
    """

    df = validate_telemetry(telemetry_records)

    if "trace_id" not in df.columns:
        return {}

    traced_records = df[
        df["trace_id"].notna()
    ]

    correlations = {}

    for trace_id, group in traced_records.groupby("trace_id"):
        correlations[trace_id] = (
            group.sort_values("timestamp")
            .to_dict(orient="records")
        )

    return correlations


# --------------------------------------------------
# 7. COMPLETE PREPROCESSING PIPELINE
# --------------------------------------------------

def preprocess_telemetry(telemetry_records):
    """
    Run the complete preprocessing pipeline.
    """

    parsed = parse_telemetry(telemetry_records)

    aggregated = aggregate_metrics(parsed["metrics"])

    features = extract_features(aggregated)

    traces = correlate_traces(telemetry_records)

    return {
        "all_records": parsed["all_records"],
        "metrics": parsed["metrics"],
        "events": parsed["events"],
        "aggregated_metrics": aggregated,
        "features": features,
        "trace_correlations": traces
    }
