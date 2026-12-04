
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer


class AnomalyDetector:

    def __init__(
        self,
        contamination=0.10,
        random_state=42,
        min_baseline_samples=20
    ):

        if not 0 < contamination <= 0.5:
            raise ValueError(
                "Contamination must be between 0 and 0.5."
            )

        self.model = IsolationForest(
            n_estimators=100,
            contamination=contamination,
            random_state=random_state
        )

        self.imputer = SimpleImputer(strategy="median")

        self.feature_columns = [
            "mean",
            "min",
            "max",
            "std",
            "count",
            "hour",
            "minute"
        ]

        self.min_baseline_samples = min_baseline_samples
        self.is_trained = False
        self.baseline_metadata = {}

    def _prepare_features(self, features):

        missing_columns = [
            col for col in self.feature_columns
            if col not in features.columns
        ]

        if missing_columns:
            raise ValueError(
                f"Missing required features: {missing_columns}"
            )

        X = features[self.feature_columns].copy()

        X = X.apply(pd.to_numeric, errors="coerce")

        X = X.replace(
            [float("inf"), float("-inf")],
            float("nan")
        )

        if X.isna().all().any():
            invalid_columns = X.columns[X.isna().all()].tolist()

            raise ValueError(
                f"Features contain only missing values: {invalid_columns}"
            )

        return X

    def fit(self, normal_features):

        if normal_features.empty:
            raise ValueError(
                "Normal baseline data cannot be empty."
            )

        if len(normal_features) < self.min_baseline_samples:
            raise ValueError(
                f"Insufficient baseline data: "
                f"{len(normal_features)} feature rows available. "
                f"At least {self.min_baseline_samples} are required. "
                f"Collect more healthy telemetry."
            )

        X = self._prepare_features(normal_features)

        X = self.imputer.fit_transform(X)

        self.model.fit(X)

        self.is_trained = True

        self.baseline_metadata = {
            "baseline_samples": len(normal_features),
            "minimum_required_samples": self.min_baseline_samples,
            "contamination": self.model.contamination,
            "feature_columns": self.feature_columns,
            "status": "trained"
        }

        return self

    def predict(self, input_features):

        if not self.is_trained:
            raise RuntimeError(
                "Train the model before prediction."
            )

        if input_features.empty:
            return input_features.copy()

        X = self._prepare_features(input_features)

        X = self.imputer.transform(X)

        results = input_features.copy()

        results["anomaly_prediction"] = self.model.predict(X)

        results["anomaly_score"] = (
            self.model.decision_function(X)
        )

        results["is_anomaly"] = (
            results["anomaly_prediction"] == -1
        )

        return results


def detect_anomalies(normal_features, input_features):

    detector = AnomalyDetector()

    detector.fit(normal_features)

    return detector.predict(input_features)
