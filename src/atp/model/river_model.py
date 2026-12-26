"""River incremental lap-time model with local persistence."""

import pickle
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from river import linear_model, preprocessing

from atp.model.features import make_features_v1


class RiverLapTimeModel:
    """Predict lap-time residuals around a training-mean baseline."""

    def __init__(self) -> None:
        self.baseline: float | None = None
        self.model = preprocessing.StandardScaler() | linear_model.LinearRegression()

    def fit(self, records: Iterable[Mapping[str, Any]]) -> "RiverLapTimeModel":
        """Learn from training records in their supplied order."""

        lap_records = list(records)
        if not lap_records:
            raise ValueError("Training records cannot be empty")

        actual_times = [float(row["lap_time_s"]) for row in lap_records]
        self.baseline = sum(actual_times) / len(actual_times)

        for row in lap_records:
            features = make_features_v1(row)
            actual = float(row["lap_time_s"])
            self.model.learn_one(features, actual - self.baseline)
        return self

    def predict_one(self, row: Mapping[str, Any]) -> float:
        """Predict without updating model state."""

        if self.baseline is None:
            raise RuntimeError("Model must be fitted before prediction")
        return self.baseline + float(self.model.predict_one(make_features_v1(row)))

    def predict_batch(
        self,
        records: Iterable[Mapping[str, Any]],
    ) -> list[float]:
        """Predict a batch while keeping all model state frozen."""

        return [self.predict_one(row) for row in records]

    def update_one(self, row: Mapping[str, Any]) -> float:
        """Predict first, then learn from the observed lap-time target."""

        if "lap_time_s" not in row:
            raise ValueError("lap_time_s is required for incremental update")
        prediction = self.predict_one(row)
        actual = float(row["lap_time_s"])
        if self.baseline is None:
            raise RuntimeError("Model must be fitted before update")
        self.model.learn_one(make_features_v1(row), actual - self.baseline)
        return actual - prediction

    def save(self, path: Path) -> None:
        """Serialize the fitted model to a local file."""

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as model_file:
            pickle.dump(self, model_file)

    @classmethod
    def load(cls, path: Path) -> "RiverLapTimeModel":
        """Load a model previously created by save()."""

        with Path(path).open("rb") as model_file:
            model = pickle.load(model_file)
        if not isinstance(model, cls):
            raise TypeError("Serialized object is not a RiverLapTimeModel")
        return model
