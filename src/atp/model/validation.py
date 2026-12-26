"""Data and session validation helpers for pre-streaming laps."""

from collections.abc import Iterable

import pandas as pd

REQUIRED_LAP_COLUMNS = (
    "event_id",
    "session_id",
    "team_id",
    "driver_id",
    "lap_number",
    "tyre_compound",
    "tyre_age_laps",
    "fuel_kg",
    "track_temperature_c",
    "lap_time_s",
)

VALID_TEAMS = {"spartans", "vikings", "levi"}
VALID_COMPOUNDS = {"soft", "medium", "hard"}


def validate_lap_frame(frame: pd.DataFrame) -> None:
    """Validate required fields and common lap-data invariants."""

    missing_columns = sorted(set(REQUIRED_LAP_COLUMNS) - set(frame.columns))
    if missing_columns:
        raise ValueError(f"Missing required lap columns: {', '.join(missing_columns)}")
    if frame.empty:
        raise ValueError("Lap data cannot be empty")
    if frame[list(REQUIRED_LAP_COLUMNS)].isna().any().any():
        raise ValueError("Lap data contains missing required values")
    if not frame["event_id"].is_unique:
        raise ValueError("Duplicate event IDs detected")

    unknown_teams = set(frame["team_id"]) - VALID_TEAMS
    if unknown_teams:
        raise ValueError(f"Unknown team IDs: {sorted(unknown_teams)}")

    unknown_compounds = set(frame["tyre_compound"]) - VALID_COMPOUNDS
    if unknown_compounds:
        raise ValueError(f"Unknown tyre compounds: {sorted(unknown_compounds)}")

    if (frame["lap_number"] < 1).any():
        raise ValueError("Lap numbers must be positive")
    if (frame["tyre_age_laps"] < 0).any():
        raise ValueError("Tyre ages cannot be negative")
    if (frame["fuel_kg"] < 0).any():
        raise ValueError("Fuel cannot be negative")
    if (frame["lap_time_s"] <= 0).any():
        raise ValueError("Lap times must be positive")


def require_disjoint_sessions(
    first_ids: Iterable[str],
    second_ids: Iterable[str],
) -> None:
    """Raise if two datasets share any session identifier."""

    overlap = set(first_ids) & set(second_ids)
    if overlap:
        raise ValueError(f"Session overlap detected: {len(overlap)} sessions")
