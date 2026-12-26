"""the river library is a streaming machine learning library for Python. It is designed to work with data streams, allowing for online learning and incremental updates to models. This script trains a linear regression model using the river library to predict lap times based on various features of the race data. The model is evaluated against a constant baseline to measure its performance improvement."""

""" this block of code is a script that trains a linear regression model using the river library to predict lap times based on various features of race data. It reads training and testing data from CSV files, ensures there is no overlap between training and testing sessions, filters out pit-stop laps, calculates a constant baseline from the training data, and then trains the model to learn adjustments to this baseline. Finally, it evaluates the model's performance against the baseline using mean absolute error (MAE) and prints the results. """


from pathlib import Path

import pandas as pd
from river import linear_model, preprocessing


def make_features(row: dict) -> dict[str, float]:
    # extracts relevant features from a row of race data and returns them as a dictionary of feature names and their corresponding float values.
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
    train = train.loc[~train["pit_stop"].astype(str).str.lower().eq("true")].copy()

    test = test.loc[~test["pit_stop"].astype(str).str.lower().eq("true")].copy()

    if train.empty or test.empty:
        raise ValueError("Training and test data cannot be empty")

    # calculate the constant baseline using training data only.
    baseline = float(train["lap_time_s"].mean())

    model = preprocessing.StandardScaler() | linear_model.LinearRegression()
    # this model line creates a ML Model pipeline that first standardizes the features using StandardScaler and then apply Linear Regression to learn the relationship beytween the features and the target variable (lap time).
    # The pipeline allows for sequential processing of the data, where the output of one step is passed as input to the next step.

    for row in train.to_dict(orient="records"):
        features = make_features(row)
        actual = float(row["lap_time_s"])
        model.learn_one(features, actual - baseline)
    # the for loop iterates over each row in the training data , extracts the relevant features using the make_features function , and then updates the model using the learn_one method. the target variable for the model is the difference bwteen the actual lap time and baseline , allowing the model to learn adjustments to the basline prediction based on the features of the race data.

    baseline_errors = []
    river_errors = []

    for row in test.to_dict(orient="records"):
        features = make_features(row)
        actual = float(row["lap_time_s"])
        baseline_errors.append(abs(actual - baseline))
        river_prediction = baseline + model.predict_one(features)
        river_errors.append(abs(actual - river_prediction))

    baseline_mae = sum(baseline_errors) / len(baseline_errors)
    river_mae = sum(river_errors) / len(river_errors)

    print("=== RIVER MODEL EVALUATION ===")
    print(f"Training normal laps: {len(train)}")
    print(f"Testing normal laps: {len(test)}")
    print(f"Constant baseline MAE: {baseline_mae:.4f}s")
    print(f"River model MAE: {river_mae:.4f}s")
    print(f"MAE improvement: {baseline_mae - river_mae:.4f}s")

    # Preserve each prediction error alongside its race metadata.
    diagnostics = test[["session_id", "team_id", "tyre_compound"]].copy()

    diagnostics["baseline_error_s"] = baseline_errors
    diagnostics["river_error_s"] = river_errors

    # Compare both models across teams, tyre compounds and sessions.
    for group_column in ("team_id", "tyre_compound", "session_id"):
        summary = diagnostics.groupby(group_column).agg(
            laps=("baseline_error_s", "size"),
            baseline_mae_s=("baseline_error_s", "mean"),
            river_mae_s=("river_error_s", "mean"),
        )

        summary["river_improvement_s"] = (
            summary["baseline_mae_s"] - summary["river_mae_s"]
        )

        heading = group_column.replace("_", " ").upper()

        print(f"\n=== MAE BY {heading} ===")
        print(summary.round(4).to_string())

    # Count how many individual sessions River wins.
    session_errors = diagnostics.groupby("session_id").agg(
        baseline_mae_s=("baseline_error_s", "mean"),
        river_mae_s=("river_error_s", "mean"),
    )

    river_wins = (
        session_errors["river_mae_s"] < session_errors["baseline_mae_s"]
    ).sum()

    print("\n=== SESSION COMPARISON ===")
    print(f"River performs better on {river_wins}/{len(session_errors)} sessions")


if __name__ == "__main__":
    main()
