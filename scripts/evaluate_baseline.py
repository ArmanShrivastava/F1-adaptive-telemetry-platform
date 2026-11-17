
"""Evaluate a simple lap-time prediction baseline."""

from pathlib import Path

import pandas as pd

DATA_PATH = Path("data/generated/race-demo-001/laps.csv")
TRAIN_END_LAP = 6


def main() -> None:
    # Read the saved race laps from the CSV file.
    df = pd.read_csv(DATA_PATH)

    # Skip pit-stop laps because their times include the stop.
    normal_laps = df.loc[
        df["pit_stop"].astype(str).str.lower().eq("false")
    ].copy()

    # Use early laps to train the model.
    train = normal_laps.loc[
        normal_laps["lap_number"] <= TRAIN_END_LAP
    ]

    # Use later laps to check how well the model works.
    test = normal_laps.loc[
        normal_laps["lap_number"] > TRAIN_END_LAP
    ].copy()

    # Stop if there are no laps to train or test with.
    if train.empty or test.empty:
        raise ValueError("Training and test data must not be empty")

    # Use the average training lap time as the prediction.
    baseline_prediction = float(train["lap_time_s"].mean())

    # Give every test lap the same prediction.
    test["predicted_lap_time_s"] = baseline_prediction

    # Find the size of the error for each prediction.
    test["absolute_error_s"] = (
        test["lap_time_s"] - test["predicted_lap_time_s"]
    ).abs()

    # MAE is the average size of all prediction errors.
    mae = float(test["absolute_error_s"].mean())

    # Print the overall results.
    print("=== BASELINE MODEL EVALUATION ===")
    print(f"Training samples: {len(train)}")
    print(f"Test samples: {len(test)}")
    print(f"Predicted lap time: {baseline_prediction:.3f}s")
    print(f"Test MAE: {mae:.3f}s")

    # Print the average error for each team.
    print("\n=== TEAM-WISE EVALUATION ===")
    print(
        test.groupby("team_id")["absolute_error_s"]
        .mean()
        .round(3)
    )


if __name__ == "__main__":
    main()
