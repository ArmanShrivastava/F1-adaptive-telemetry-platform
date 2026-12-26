"""Run the frozen V1 champion on the genuinely untouched test split."""

import json
import math
from pathlib import Path

import pandas as pd

from atp.model.river_model import RiverLapTimeModel
from atp.model.validation import (
    require_disjoint_sessions,
    validate_lap_frame,
)


def filter_normal_laps(frame: pd.DataFrame) -> pd.DataFrame:
    """Exclude pit-stop laps consistently."""

    return frame.loc[~frame["pit_stop"].astype(str).str.lower().eq("true")].copy()


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    split_dir = root / "data/generated/ml-v1/splits"

    train = pd.read_csv(split_dir / "train.csv")
    test = pd.read_csv(split_dir / "test.csv")
    validate_lap_frame(train)
    validate_lap_frame(test)

    require_disjoint_sessions(
        set(train["session_id"]),
        set(test["session_id"]),
    )

    train = filter_normal_laps(train)
    test = filter_normal_laps(test)
    if train.empty or test.empty:
        raise ValueError("Training and test data cannot be empty")

    model = RiverLapTimeModel().fit(train.to_dict(orient="records"))
    predictions = model.predict_batch(test.to_dict(orient="records"))

    test = test.copy()
    test["predicted_lap_time_s"] = predictions
    test["baseline_prediction_s"] = model.baseline
    test["baseline_error_s"] = (test["lap_time_s"] - model.baseline).abs()
    test["v1_error_s"] = (test["lap_time_s"] - test["predicted_lap_time_s"]).abs()

    baseline_mae = float(test["baseline_error_s"].mean())
    v1_mae = float(test["v1_error_s"].mean())
    v1_rmse = math.sqrt(
        float((test["lap_time_s"] - test["predicted_lap_time_s"]).pow(2).mean())
    )

    print("=== FROZEN V1 FINAL HELD-OUT TEST ===")
    print(f"Training sessions: {train['session_id'].nunique()}")
    print(f"Test sessions: {test['session_id'].nunique()}")
    print(f"Training normal laps: {len(train)}")
    print(f"Test normal laps: {len(test)}")
    print(f"Constant baseline MAE: {baseline_mae:.4f}s")
    print(f"V1 MAE: {v1_mae:.4f}s")
    print(f"V1 RMSE: {v1_rmse:.4f}s")
    print(f"V1 improvement over baseline: {baseline_mae - v1_mae:+.4f}s")

    for column in ("team_id", "tyre_compound", "session_id"):
        print(f"\n=== MAE BY {column.upper()} ===")
        print(
            test.groupby(column)
            .agg(
                laps=("v1_error_s", "size"),
                baseline_mae_s=("baseline_error_s", "mean"),
                v1_mae_s=("v1_error_s", "mean"),
            )
            .round(4)
            .to_string()
        )

    artifact = root / "data/generated/ml-v1/models/v1-river.pkl"
    model.save(artifact)
    print(f"\nSaved model: {artifact}")

    metadata = {
        "model_name": "River V1",
        "serialization": "pickle",
        "security": "Load only trusted local artifacts.",
        "feature_schema": [
            "lap_number",
            "tyre_age_laps",
            "team_spartans",
            "team_vikings",
            "tyre_soft",
            "tyre_medium",
        ],
        "training": {
            "session_count": int(train["session_id"].nunique()),
            "normal_laps": len(train),
            "baseline_lap_time_s": model.baseline,
            "pit_laps_excluded": True,
            "training_order": "source CSV row order",
        },
        "test": {
            "session_count": int(test["session_id"].nunique()),
            "normal_laps": len(test),
            "baseline_mae_s": baseline_mae,
            "v1_mae_s": v1_mae,
            "v1_rmse_s": v1_rmse,
            "v1_improvement_over_baseline_s": baseline_mae - v1_mae,
        },
    }
    metadata_path = artifact.with_suffix(".json")
    metadata_path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"Saved model metadata: {metadata_path}")


if __name__ == "__main__":
    main()
