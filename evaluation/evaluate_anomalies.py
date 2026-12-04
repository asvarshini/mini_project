
import pandas as pd

from sklearn.metrics import (
    precision_score,
    recall_score,
    confusion_matrix
)


def evaluate_anomalies(predictions, ground_truth):
    """
    Evaluate anomaly detection against known ground-truth labels.

    predictions:
        DataFrame containing is_anomaly.

    ground_truth:
        List of labels:
        1 = actual anomaly
        0 = actual normal observation

    Ground-truth labels are used only for evaluation,
    never as model input features.
    """

    if len(predictions) != len(ground_truth):
        raise ValueError(
            "Predictions and ground-truth labels must have equal lengths."
        )

    if len(ground_truth) == 0:
        raise ValueError("Evaluation data cannot be empty.")

    actual = pd.Series(ground_truth).astype(int)

    if not actual.isin([0, 1]).all():
        raise ValueError("Ground-truth labels must be 0 or 1.")

    predicted = predictions["is_anomaly"].astype(int)

    precision = precision_score(
        actual,
        predicted,
        zero_division=0
    )

    recall = recall_score(
        actual,
        predicted,
        zero_division=0
    )

    tn, fp, fn, tp = confusion_matrix(
        actual,
        predicted,
        labels=[0, 1]
    ).ravel()

    false_positive_rate = (
        fp / (fp + tn)
        if (fp + tn) > 0
        else 0
    )

    return {
        "total_observations": len(actual),
        "true_positives": int(tp),
        "true_negatives": int(tn),
        "false_positives": int(fp),
        "false_negatives": int(fn),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_positive_rate": round(
            false_positive_rate, 4
        )
    }


def measure_detection_latency(start_time, end_time):
    """
    Calculate detection latency in milliseconds.
    """

    return round(
        (end_time - start_time) * 1000,
        3
    )


def evaluate_root_cause_ranking(
    predicted_root_causes,
    actual_root_cause
):
    """
    Evaluate root-cause ranking using Top-1 and Top-3 accuracy.

    predicted_root_causes:
        Ordered list of predicted root causes.

    actual_root_cause:
        Known ground-truth root cause.
    """

    if not predicted_root_causes:
        return {
            "top_1_correct": False,
            "top_3_correct": False
        }

    top_1_correct = (
        predicted_root_causes[0] == actual_root_cause
    )

    top_3_correct = (
        actual_root_cause in predicted_root_causes[:3]
    )

    return {
        "top_1_correct": top_1_correct,
        "top_3_correct": top_3_correct
    }
