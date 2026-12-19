import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer


class AnomalyDetector:
    """
    Isolation Forest anomaly detector with:
      - baseline quality validation
      - per-service/metric robust baseline statistics (median / MAD)
      - anomaly severity classification
      - detection explanation

    The Isolation Forest remains the primary detector. Robust statistics are
    used to classify severity and explain the detection, not to silently
    replace the model.
    """

    SEVERITY_BANDS = (
        (0.80, "critical"),
        (0.55, "high"),
        (0.30, "medium"),
        (0.0, "low"),
    )

    def __init__(
        self,
        contamination=0.10,
        random_state=42,
        min_baseline_samples=20,
        robust_z_threshold=6.0,
    ):
        if not 0 < contamination <= 0.5:
            raise ValueError("Contamination must be between 0 and 0.5.")

        self.model = IsolationForest(
            n_estimators=100,
            contamination=contamination,
            random_state=random_state,
        )
        self.imputer = SimpleImputer(strategy="median")

        # Clock features (hour/minute) are extracted for compatibility but
        # excluded from the anomaly model: an unseen hour/time would dominate
        # the distance and hide real metric deviations.
        self.feature_columns = [
            "mean", "min", "max", "std", "count",
        ]

        self.min_baseline_samples = min_baseline_samples
        self.robust_z_threshold = robust_z_threshold
        self.is_trained = False
        self.baseline_metadata = {}
        self.baseline_stats = {}
        self.baseline_quality = {}

    def _prepare_features(self, features):
        missing_columns = [
            col for col in self.feature_columns if col not in features.columns
        ]
        if missing_columns:
            raise ValueError(f"Missing required features: {missing_columns}")

        X = features[self.feature_columns].copy()
        X = X.apply(pd.to_numeric, errors="coerce")
        X = X.replace([float("inf"), float("-inf")], float("nan"))

        if X.isna().all().any():
            invalid_columns = X.columns[X.isna().all()].tolist()
            raise ValueError(
                f"Features contain only missing values: {invalid_columns}"
            )
        return X

    def assess_baseline_quality(self, normal_features):
        rows = len(normal_features)
        services = (
            normal_features["service"].dropna().nunique()
            if "service" in normal_features.columns else 0
        )
        metrics = (
            normal_features["name"].dropna().nunique()
            if "name" in normal_features.columns else 0
        )

        warnings = []
        if rows < self.min_baseline_samples:
            status = "inadequate"
            warnings.append(
                f"Only {rows} baseline feature rows; at least "
                f"{self.min_baseline_samples} are required."
            )
        elif rows < 20:
            status = "limited"
            warnings.append(
                f"Baseline has {rows} feature rows. Results are preliminary."
            )
        else:
            status = "adequate"

        if services and rows < services * 5:
            warnings.append(
                "Baseline covers few observations per service; "
                "service-specific comparison is weak."
            )

        if metrics and rows < metrics * 3:
            warnings.append(
                "Baseline covers few observations per metric; "
                "some metrics may lack a reliable baseline."
            )

        # Check variance; a constant baseline cannot detect degradation well.
        numeric = normal_features[
            [c for c in ("mean", "min", "max", "std", "count") if c in normal_features.columns]
        ].apply(pd.to_numeric, errors="coerce")
        if not numeric.empty and numeric.std(numeric_only=True).fillna(0).max() == 0:
            warnings.append("Baseline features have zero variance.")
            if status == "adequate":
                status = "limited"

        return {
            "status": status,
            "feature_rows": rows,
            "services": int(services),
            "metrics": int(metrics),
            "recommended_minimum": 20,
            "warnings": warnings,
            "reliable": status == "adequate",
            "message": (
                "Baseline contains sufficient feature rows and variation."
                if status == "adequate"
                else "Baseline is small or limited. Anomaly results are preliminary."
            ),
        }

    def _fit_baseline_stats(self, normal_features):
        stats = {}
        if "service" not in normal_features.columns or "name" not in normal_features.columns:
            return stats

        for (service, name), group in normal_features.groupby(["service", "name"]):
            values = pd.to_numeric(group["mean"], errors="coerce").dropna()
            if values.empty:
                continue
            median = float(values.median())
            mad = float((values - median).abs().median())
            stats[(str(service), str(name))] = {
                "median": median,
                "mad": mad,
                "std": float(values.std()) if len(values) > 1 else 0.0,
                "samples": int(len(values)),
            }
        return stats

    def fit(self, normal_features):
        if normal_features.empty:
            raise ValueError("Normal baseline data cannot be empty.")

        self.baseline_quality = self.assess_baseline_quality(normal_features)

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

        self.baseline_stats = self._fit_baseline_stats(normal_features)
        self.is_trained = True

        self.baseline_metadata = {
            "baseline_samples": len(normal_features),
            "minimum_required_samples": self.min_baseline_samples,
            "contamination": self.model.contamination,
            "robust_z_threshold": self.robust_z_threshold,
            "feature_columns": self.feature_columns,
            "status": "trained",
            "baseline_quality": self.baseline_quality,
        }
        return self

    def _severity(self, score, robust_z):
        # Combine model decision score and robust z-score.
        model_severity = min(max(-float(score) / 0.5, 0.0), 1.0)
        z = abs(robust_z) if robust_z is not None and not np.isnan(robust_z) else 0.0
        z_severity = min(z / max(self.robust_z_threshold * 1.5, 1.0), 1.0)
        combined = min(1.0, max(model_severity, z_severity))

        for threshold, label in self.SEVERITY_BANDS:
            if combined >= threshold:
                return label, round(combined, 4)
        return "low", round(combined, 4)

    def predict(self, input_features):
        if not self.is_trained:
            raise RuntimeError("Train the model before prediction.")

        if input_features.empty:
            return input_features.copy()

        X = self._prepare_features(input_features)
        X_imputed = self.imputer.transform(X)

        results = input_features.copy()
        results["anomaly_prediction"] = self.model.predict(X_imputed)
        results["anomaly_score"] = self.model.decision_function(X_imputed)

        baseline_mean = []
        baseline_mad = []
        robust_z = []
        baseline_samples = []

        for _, row in input_features.iterrows():
            key = (str(row.get("service")), str(row.get("name")))
            stat = self.baseline_stats.get(key)
            value = pd.to_numeric(pd.Series([row.get("mean")]), errors="coerce").iloc[0]

            if stat:
                b_mean = stat["median"]
                b_mad = stat["mad"]
                scale = 1.4826 * b_mad if b_mad > 0 else stat["std"]
                if not scale or scale <= 0:
                    scale = max(abs(b_mean) * 0.1, 1e-6)
                z = (float(value) - b_mean) / scale if pd.notna(value) else 0.0
            else:
                b_mean = np.nan
                b_mad = np.nan
                z = 0.0

            baseline_mean.append(b_mean)
            baseline_mad.append(b_mad)
            robust_z.append(z)
            baseline_samples.append(stat["samples"] if stat else 0)

        results["baseline_median"] = baseline_mean
        results["baseline_mad"] = baseline_mad
        results["robust_z"] = robust_z

        # Isolation Forest is the primary detector. Because tree splits stay
        # inside the baseline feature range, a sustained outlier beyond the
        # training range can be missed. The robust baseline deviation guard
        # marks a point when |robust z| exceeds the configurable threshold
        # and the service/metric has enough baseline samples.
        forest_flag = results["anomaly_prediction"] == -1
        robust_flag = pd.Series(
            [
                abs(z) >= self.robust_z_threshold and samples >= 5
                for z, samples in zip(robust_z, baseline_samples)
            ],
            index=results.index,
        )
        results["forest_anomaly"] = forest_flag
        results["robust_deviation"] = robust_flag
        results["is_anomaly"] = forest_flag | robust_flag

        severity_labels = []
        severity_scores = []
        explanations = []

        for index, (_, row) in enumerate(results.iterrows()):
            z_value = robust_z[index]
            label, sev_score = self._severity(row["anomaly_score"], z_value)
            severity_labels.append(label)
            severity_scores.append(sev_score)

            if row["is_anomaly"]:
                direction = "above" if z_value > 0 else "below"
                source = []
                if row["forest_anomaly"]:
                    source.append(f"Isolation Forest score={float(row['anomaly_score']):.4f}")
                if row["robust_deviation"]:
                    source.append(
                        f"robust baseline deviation z={z_value:.2f} "
                        f"(threshold {self.robust_z_threshold})"
                    )
                explanations.append(
                    f"Deviation {direction} baseline: " + "; ".join(source) + "."
                )
            else:
                explanations.append(
                    f"Within baseline range (robust z={z_value:.2f})."
                )

        results["anomaly_severity"] = severity_labels
        results["severity_score"] = severity_scores
        results["detection_explanation"] = explanations

        return results


def detect_anomalies(normal_features, input_features):
    detector = AnomalyDetector()
    detector.fit(normal_features)
    return detector.predict(input_features)
