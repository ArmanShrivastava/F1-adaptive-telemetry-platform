"""Reusable feature transformations for lap-time prediction."""

from collections.abc import Mapping
from typing import Any

V1_FEATURE_NAMES = (
    "lap_number",
    "tyre_age_laps",
    "team_spartans",
    "team_vikings",
    "tyre_soft",
    "tyre_medium",
)


def make_features_v1(row: Mapping[str, Any]) -> dict[str, float]:
    """Create the champion V1 feature dictionary from a lap record."""

    team_id = str(row["team_id"])
    compound = str(row["tyre_compound"])
    return {
        "lap_number": float(row["lap_number"]),
        "tyre_age_laps": float(row["tyre_age_laps"]),
        "team_spartans": float(team_id == "spartans"),
        "team_vikings": float(team_id == "vikings"),
        "tyre_soft": float(compound == "soft"),
        "tyre_medium": float(compound == "medium"),
    }
