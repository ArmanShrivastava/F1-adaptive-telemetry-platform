
"""Train River and evaluate on unseen race sessions."""

from pathlib import Path

import pandas as pd
from river import linear_model, preprocessing


def make_features(row: dict) -> dict[str, float]:
    """Use only information known before completing a lap."""

    return {
        "lap_number": float(row["lap_number"]),
        "tyre_age_laps": float(row["tyre_age_laps"]),
        "team_spartans": float(row["team_id"] == "spartans"),
        "team_vikings": float(row["team_id"] == "vikings"),
        "tyre_soft": float(row["tyre_compound"] == "soft"),
        "tyre_medium": float(row["tyre_compound"] == "medium"),
    }


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    split_dir = root / "data/generated/ml-v1/splits"

    train = pd.read_csv(split_dir / "train.csv")
    test = pd.read_csv(split_dir / "test.csv")

    train_ids = set(train["session_id"])
    test_ids = set(test["session_id"])

    if not train_ids.isdisjoint(test_ids):
        raise ValueError("Training and test sessions overlap")

    # Exclude pit-stop laps for a fair baseline comparison.
    train = train.loc[
        ~train["pit_stop"].astype(str).str.lower().eq("true")
    ].copy()

    test = test.loc[
        ~test["pit_stop"].astype(str).str.lower().eq("true")
    ].copy()

    if train.empty or test.empty:
        raise ValueError("Training and test data cannot be empty")

    # Calculate the constant baseline using training data only.
    baseline = float(train["lap_time_s"].mean())

    # River learns adjustments to the baseline.
    model = (
        preprocessing.StandardScaler()
        | linear_model.LinearRegression()
    )

    for row in train.to_dict(orient="records"):
        features = make_features(row)
        actual = float(row["lap_time_s"])

        model.learn_one(features, actual - baseline)

    baseline_errors = []
    river_errors = []

    # Test the trained model WITHOUT updating it.
    for row in test.to_dict(orient="records"):
        features = make_features(row)
        actual = float(row["lap_time_s"])

        predicted = baseline + model.predict_one(features)

        baseline_errors.append(abs(actual - baseline))
        river_errors.append(abs(actual - predicted))

    baseline_mae = sum(baseline_errors) / len(baseline_errors)
    river_mae = sum(river_errors) / len(river_errors)

    print("=== RIVER MODEL EVALUATION ===")
    print(f"Training normal laps: {len(train)}")
    print(f"Testing normal laps: {len(test)}")
    print(f"Constant baseline MAE: {baseline_mae:.4f}s")
    print(f"River model MAE: {river_mae:.4f}s")
    print(f"MAE improvement: {baseline_mae - river_mae:.4f}s")


if __name__ == "__main__":
    main()
