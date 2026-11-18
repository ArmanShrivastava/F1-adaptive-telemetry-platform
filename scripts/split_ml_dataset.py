
"""Split synthetic telemetry into train and test datasets."""

from pathlib import Path

import pandas as pd

from atp.model.split import split_sessions


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    input_path = project_root / "data/generated/ml-v1/laps.csv"
    output_dir = project_root / "data/generated/ml-v1/splits"

    df = pd.read_csv(input_path)

    if df["session_id"].isna().any():
        raise ValueError("Session IDs cannot be missing")

    if not df["event_id"].is_unique:
        raise ValueError("Duplicate event IDs detected")

    train_ids, test_ids = split_sessions(
        df["session_id"],
        train_fraction=0.8,
    )

    train_df = df.loc[
        df["session_id"].isin(train_ids)
    ].copy()

    test_df = df.loc[
        df["session_id"].isin(test_ids)
    ].copy()

    # No session may appear in both datasets.
    assert train_ids.isdisjoint(test_ids)

    # No records should be lost.
    assert len(train_df) + len(test_df) == len(df)

    output_dir.mkdir(parents=True, exist_ok=True)

    train_df.to_csv(output_dir / "train.csv", index=False)
    test_df.to_csv(output_dir / "test.csv", index=False)

    print("=== DATASET SPLIT ===")
    print(f"Training sessions: {len(train_ids)}")
    print(f"Testing sessions: {len(test_ids)}")
    print(f"Training laps: {len(train_df)}")
    print(f"Testing laps: {len(test_df)}")
    print(f"Session overlap: {len(train_ids & test_ids)}")


if __name__ == "__main__":
    main()
