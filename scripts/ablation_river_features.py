"""Evaluate individual and combined River feature groups."""

import json
from functools import partial
from pathlib import Path

import pandas as pd
from compare_river_features import (
    evaluate_model,
    filter_normal_laps,
    make_features_v1,
    make_features_v2,
)


def make_ablation_features(
    row: dict,
    compound_age: bool = False,
    fuel: bool = False,
    temperature: bool = False,
) -> dict[str, float]:
    """Build features using independently configurable groups."""

    features = make_features_v1(row)
    enhanced = make_features_v2(row)

    # Group A: Replace generic tyre age.
    if compound_age:
        features.pop("tyre_age_laps")

        for key in (
            "tyre_age_soft",
            "tyre_age_medium",
            "tyre_age_hard",
        ):
            features[key] = enhanced[key]

    # Group B: Add starting fuel.
    if fuel:
        features["fuel_start_kg"] = enhanced["fuel_start_kg"]

    # Group C: Add temperature deviation.
    if temperature:
        features["temperature_deviation_c"] = enhanced["temperature_deviation_c"]

    return features


EXPERIMENTS = {
    "V1": (False, False, False),
    "A": (True, False, False),
    "B": (False, True, False),
    "C": (False, False, True),
    "AB": (True, True, False),
    "AC": (True, False, True),
    "BC": (False, True, True),
    "V2": (True, True, True),
}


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

    # Verify that the feature switches reproduce V1 and V2.
    for row in fit_records + validation_records:
        assert make_ablation_features(row) == make_features_v1(row)
        assert make_ablation_features(row, True, True, True) == make_features_v2(row)

    diagnostics = validation[["session_id", "team_id", "tyre_compound"]].copy()

    diagnostics["baseline"] = (validation["lap_time_s"] - baseline).abs()

    baseline_mae = diagnostics["baseline"].mean()

    results = []

    for name, (compound_age, fuel, temperature) in EXPERIMENTS.items():
        feature_builder = partial(
            make_ablation_features,
            compound_age=compound_age,
            fuel=fuel,
            temperature=temperature,
        )

        errors = evaluate_model(
            fit_records,
            validation_records,
            baseline,
            feature_builder,
        )

        diagnostics[name] = errors

        results.append(
            {
                "experiment": name,
                "compound_age": compound_age,
                "fuel": fuel,
                "temperature": temperature,
                "features": len(feature_builder(fit_records[0])),
                "mae_s": diagnostics[name].mean(),
            }
        )

    summary = pd.DataFrame(results).set_index("experiment")

    v1_mae = summary.loc["V1", "mae_s"]

    summary["vs_baseline_s"] = baseline_mae - summary["mae_s"]
    summary["vs_v1_s"] = v1_mae - summary["mae_s"]

    # Compare performance across independent sessions.
    session_summary = diagnostics.groupby("session_id")[
        ["baseline", *EXPERIMENTS.keys()]
    ].mean()

    for name in EXPERIMENTS:
        summary.loc[name, "sessions_vs_baseline"] = int(
            (session_summary[name] < session_summary["baseline"]).sum()
        )

        summary.loc[name, "sessions_vs_v1"] = int(
            (session_summary[name] < session_summary["V1"]).sum()
        )

    summary = summary.sort_values("mae_s")

    print("=== RIVER FEATURE ABLATION ===")
    print(f"Fit sessions: {len(fit_sessions)}")
    print(f"Validation sessions: {len(validation_sessions)}")
    print(f"Fit normal laps: {len(fit)}")
    print(f"Validation normal laps: {len(validation)}")
    print(f"Constant baseline MAE: {baseline_mae:.4f}s")

    print("\n=== EXPERIMENT RANKING ===")
    print(summary.round(4).to_string())

    print("\n=== MAE BY TEAM ===")
    print(
        diagnostics.groupby("team_id")[["baseline", *EXPERIMENTS.keys()]]
        .mean()
        .round(4)
        .to_string()
    )

    print("\n=== MAE BY TYRE COMPOUND ===")
    print(
        diagnostics.groupby("tyre_compound")[["baseline", *EXPERIMENTS.keys()]]
        .mean()
        .round(4)
        .to_string()
    )

    print("\n=== MAE BY SESSION ===")
    print(session_summary.round(4).to_string())

    best = summary.index[0]

    print("\n=== BEST VALIDATION EXPERIMENT ===")
    print(f"Experiment: {best}")
    print(f"MAE: {summary.loc[best, 'mae_s']:.4f}s")
    print(f"Improvement over V1: {summary.loc[best, 'vs_v1_s']:+.4f}s")

    interaction_frame = validation[
        ["lap_number", "fuel_kg", "tyre_age_laps", "track_temperature_c"]
    ].copy()
    interaction_frame["starting_fuel_kg"] = (
        interaction_frame["fuel_kg"] + 0.7
    )
    interaction_frame["temperature_deviation_c"] = (
        interaction_frame["track_temperature_c"] - 30.0
    ).abs()

    correlation = interaction_frame.corr(numeric_only=True)
    lap_fuel_correlation = correlation.loc["lap_number", "starting_fuel_kg"]
    lap_age_correlation = correlation.loc["lap_number", "tyre_age_laps"]

    print("\n=== FEATURE INTERACTION DIAGNOSTICS ===")
    print(f"Lap number vs starting fuel correlation: {lap_fuel_correlation:.4f}")
    print(f"Lap number vs generic tyre age correlation: {lap_age_correlation:.4f}")

    team_summary = diagnostics.groupby("team_id")[
        ["baseline", *EXPERIMENTS.keys()]
    ].mean()
    compound_summary = diagnostics.groupby("tyre_compound")[
        ["baseline", *EXPERIMENTS.keys()]
    ].mean()

    result_payload = {
        "fit_sessions": len(fit_sessions),
        "validation_sessions": len(validation_sessions),
        "fit_normal_laps": len(fit),
        "validation_normal_laps": len(validation),
        "constant_baseline_mae_s": baseline_mae,
        "experiments": summary.reset_index().to_dict(orient="records"),
        "team_mae_s": team_summary.to_dict(orient="index"),
        "compound_mae_s": compound_summary.to_dict(orient="index"),
        "session_mae_s": session_summary.to_dict(orient="index"),
        "best_experiment": best,
        "interaction_diagnostics": {
            "lap_number_vs_starting_fuel_correlation": lap_fuel_correlation,
            "lap_number_vs_generic_tyre_age_correlation": lap_age_correlation,
            "temperature_deviation_feature_available_at_prediction": True,
        },
    }

    output_path = split_dir.parent / "ablation_results.json"
    output_path.write_text(
        json.dumps(result_payload, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"\nMachine-readable results: {output_path}")


if __name__ == "__main__":
    main()
