"""For this first evaluation, we're deliberately excluding pit laps from both training and scoring. We'll evaluate pit-stop-aware prediction separately later."""

from pathlib import Path

import pandas as pd


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
# this line sets the path to the directory containing the traininga. nd test data splist ,
# and resolve() means it will find the absolute path to the project root directory
# and parents[1] means it will go up 2 levels in the directory structure to find the project root.

    data_dir = (
        project_root / "data/generated/ml-v1/splits"
    )
    #This lines sets the path to the directory containing the training and test data splits.

    train = pd.read_csv(data_dir / "train.csv")
    test = pd.read_csv(data_dir / "test.csv")

    train_sessions = set(train["session_id"])
    test_sessions = set(test["session_id"])
    #This lines reads the training and test data from CSV files into pandas DataFrames, and
    #then extracts the unique session IDs from each DataFrame and stores them in sets.
    
    if not train_sessions.isdisjoint(test_sessions):
        raise ValueError("Training and test sessions overlap")
    #This lines checks if there is any overlap between the training and test sessions, and raises
    #a ValueError if there is.  

    train = train.loc[
        ~train["pit_stop"].astype(str).str.lower().eq("true")
    ].copy()
    #this lines filters the training data to exclude any rows where the "pit_stop" column is True (case-insensitive), and creates a copy of the filtered DataFrame.
    # ~This is a bitwise NOT operator that negates the boolean mask created by the condition inside the brackets.

    test = test.loc[
        ~test["pit_stop"].astype(str).str.lower().eq("true")
    ].copy()
    #this lines filters the test data to exclude any rows where the "pit_stop" column is True (case-insensitive), and creates a copy of the filtered DataFrame. 

    if train.empty or test.empty:
        raise ValueError("Training and test data must not be empty")
    #this lines checks if either the training or test DataFrames are empty after filtering, and raises a ValueError if they are.

    baseline_prediction = float(train['lap_time_s'].mean())
    #this lines calculates the mean lap time from the training data and stores it as a float in the variable baseline_prediction.

    test["predicted_lap_time_s"] = baseline_prediction
    #this lines adds a new column to the test DataFrame called "predicted_lap

    test["absolute_error_s"] = (
        test["lap_time_s"] - test["predicted_lap_time_s"]
    ).abs()
    #this lines calculates the absolute error between the actual lap time and the predicted lap time for each row in the test DataFrame, and stores it in a new column called "absolute_error_s

    mae = float(test["absolute_error_s"].mean())

    print("=== HELD-OUT BASELINE EVALUATION ===")
    print(f"Training sessions: {len(train_sessions)}")
    print(f"Testing sessions: {len(test_sessions)}")
    print(f"Training normal laps: {len(train)}")
    print(f"Testing normal laps: {len(test)}")
    print(f"Baseline prediction: {baseline_prediction:.3f}s")
    print(f"Test MAE: {mae:.3f}s")

    print("\n=== TEAM-WISE EVALUATION ===")
    print(
        test.groupby("team_id")["absolute_error_s"]
        .agg(["count", "mean"])
        .round(3)
    )


if __name__ == "__main__":
    main()


#Production relevance: When evaluating an ML system, overlapping training and testing data can inflate apparent model accuracy.