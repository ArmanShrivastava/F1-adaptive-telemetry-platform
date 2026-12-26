"""Compare River feature sets using held-out validation sessions."""

from pathlib import Path

import pandas as pd
from river import linear_model, preprocessing

from atp.model.features import make_features_v1 as make_features_v1_from_module

FUEL_CONSUMPTION_PER_LAP_KG = 0.7
REFERENCE_TRACK_TEMP_C = 30.0


def make_features_v1(row: dict) -> dict[str, float]:
    """Return the original River model features."""
    return make_features_v1_from_module(row)


def make_features_v2(row: dict) -> dict[str, float]:
    """Return enhanced features based on the simulator formula."""

    tyre_age = float(row["tyre_age_laps"])
    compound = row["tyre_compound"]

    return {
        "lap_number": float(row["lap_number"]),
        "team_spartans": float(row["team_id"] == "spartans"),
        "team_vikings": float(row["team_id"] == "vikings"),
        "tyre_soft": float(compound == "soft"),
        "tyre_medium": float(compound == "medium"),
        "tyre_age_soft": tyre_age * float(compound == "soft"),
        "tyre_age_medium": tyre_age * float(compound == "medium"),
        "tyre_age_hard": tyre_age * float(compound == "hard"),
        "fuel_start_kg": (float(row["fuel_kg"]) + FUEL_CONSUMPTION_PER_LAP_KG),
        "temperature_deviation_c": abs(
            float(row["track_temperature_c"]) - REFERENCE_TRACK_TEMP_C
        ),
    }


def filter_normal_laps(frame: pd.DataFrame) -> pd.DataFrame:
    """Exclude pit-stop laps from model evaluation."""

    return frame.loc[~frame["pit_stop"].astype(str).str.lower().eq("true")].copy()


def evaluate_model(
    fit_records: list[dict],
    validation_records: list[dict],
    baseline: float,
    feature_builder,
) -> list[float]:
    """Train on fit records and return validation absolute errors."""

    model = preprocessing.StandardScaler() | linear_model.LinearRegression()

    for row in fit_records:
        features = feature_builder(row)
        actual = float(row["lap_time_s"])
        model.learn_one(features, actual - baseline)

    errors = []

    for row in validation_records:
        features = feature_builder(row)
        actual = float(row["lap_time_s"])
        prediction = baseline + model.predict_one(features)
        errors.append(abs(actual - prediction))

    return errors


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    split_dir = root / "data/generated/ml-v1/splits"

    fit = pd.read_csv(split_dir / "fit.csv")
    validation = pd.read_csv(split_dir / "validation.csv")

    fit_sessions = set(fit["session_id"])
    validation_sessions = set(validation["session_id"])

    if not fit_sessions.isdisjoint(validation_sessions):
        raise ValueError("Fit and validation sessions overlap")

    fit = filter_normal_laps(fit)
    validation = filter_normal_laps(validation)

    if fit.empty or validation.empty:
        raise ValueError("Fit and validation data cannot be empty")

    baseline = float(fit["lap_time_s"].mean())

    fit_records = fit.to_dict(orient="records")
    validation_records = validation.to_dict(orient="records")

    v1_errors = evaluate_model(
        fit_records,
        validation_records,
        baseline,
        make_features_v1,
    )

    v2_errors = evaluate_model(
        fit_records,
        validation_records,
        baseline,
        make_features_v2,
    )

    baseline_errors = (validation["lap_time_s"] - baseline).abs().tolist()

    diagnostics = validation[["session_id", "team_id", "tyre_compound"]].copy()

    diagnostics["baseline_error_s"] = baseline_errors
    diagnostics["v1_error_s"] = v1_errors
    diagnostics["v2_error_s"] = v2_errors

    baseline_mae = sum(baseline_errors) / len(baseline_errors)
    v1_mae = sum(v1_errors) / len(v1_errors)
    v2_mae = sum(v2_errors) / len(v2_errors)

    print("=== RIVER FEATURE COMPARISON ===")
    print(f"Fit sessions: {len(fit_sessions)}")
    print(f"Validation sessions: {len(validation_sessions)}")
    print(f"Fit normal laps: {len(fit)}")
    print(f"Validation normal laps: {len(validation)}")

    print("\n=== OVERALL VALIDATION MAE ===")
    print(f"Constant baseline MAE: {baseline_mae:.4f}s")
    print(f"River V1 MAE: {v1_mae:.4f}s")
    print(f"River V2 MAE: {v2_mae:.4f}s")
    print(f"V1 improvement over baseline: {baseline_mae - v1_mae:+.4f}s")
    print(f"V2 improvement over baseline: {baseline_mae - v2_mae:+.4f}s")
    print(f"V2 improvement over V1: {v1_mae - v2_mae:+.4f}s")

    # Compare by team and tyre compound separately.
    for group_column in ("team_id", "tyre_compound"):
        summary = diagnostics.groupby(group_column).agg(
            laps=("baseline_error_s", "size"),
            baseline_mae_s=("baseline_error_s", "mean"),
            v1_mae_s=("v1_error_s", "mean"),
            v2_mae_s=("v2_error_s", "mean"),
        )

        summary["v2_vs_v1_improvement_s"] = summary["v1_mae_s"] - summary["v2_mae_s"]

        print(f"\n=== COMPARISON BY {group_column.upper()} ===")
        print(summary.round(4).to_string())

    # Examine each team and compound combination.
    combination_summary = diagnostics.groupby(["team_id", "tyre_compound"]).agg(
        laps=("baseline_error_s", "size"),
        baseline_mae_s=("baseline_error_s", "mean"),
        v1_mae_s=("v1_error_s", "mean"),
        v2_mae_s=("v2_error_s", "mean"),
    )

    combination_summary["v2_vs_v1_improvement_s"] = (
        combination_summary["v1_mae_s"] - combination_summary["v2_mae_s"]
    )

    print("\n=== TEAM AND TYRE COMBINATION ===")
    print(combination_summary.round(4).to_string())

    # Examine each individual session.
    session_summary = diagnostics.groupby("session_id").agg(
        baseline_mae_s=("baseline_error_s", "mean"),
        v1_mae_s=("v1_error_s", "mean"),
        v2_mae_s=("v2_error_s", "mean"),
    )

    session_summary["v2_minus_v1_mae_s"] = (
        session_summary["v2_mae_s"] - session_summary["v1_mae_s"]
    )

    v1_wins = (session_summary["v1_mae_s"] < session_summary["baseline_mae_s"]).sum()

    v2_wins = (session_summary["v2_mae_s"] < session_summary["baseline_mae_s"]).sum()

    v2_wins_over_v1 = (session_summary["v2_mae_s"] < session_summary["v1_mae_s"]).sum()

    print("\n=== SESSION COMPARISON ===")
    print(f"V1 beats baseline: {v1_wins}/{len(session_summary)} sessions")
    print(f"V2 beats baseline: {v2_wins}/{len(session_summary)} sessions")
    print(f"V2 beats V1: {v2_wins_over_v1}/{len(session_summary)} sessions")

    print("\n=== PER-SESSION ERROR DETAILS ===")
    print(session_summary.sort_values("v2_minus_v1_mae_s").round(4).to_string())


if __name__ == "__main__":
    main()
