import pandas as pd
import pytest

from atp.model.validation import (
    require_disjoint_sessions,
    validate_lap_frame,
)


def valid_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "event_id": "race-001-spartans-SP-01-1",
                "session_id": "race-001",
                "team_id": "spartans",
                "driver_id": "SP-01",
                "lap_number": 1,
                "tyre_compound": "medium",
                "tyre_age_laps": 0,
                "fuel_kg": 14.0,
                "track_temperature_c": 30.0,
                "lap_time_s": 90.0,
            }
        ]
    )


def test_valid_lap_frame_passes() -> None:
    validate_lap_frame(valid_frame())


def test_duplicate_event_id_is_rejected() -> None:
    frame = pd.concat([valid_frame(), valid_frame()], ignore_index=True)

    with pytest.raises(ValueError, match="Duplicate event IDs"):
        validate_lap_frame(frame)


def test_unknown_team_is_rejected() -> None:
    frame = valid_frame()
    frame.loc[0, "team_id"] = "unknown"

    with pytest.raises(ValueError, match="Unknown team"):
        validate_lap_frame(frame)


def test_session_overlap_is_rejected() -> None:
    with pytest.raises(ValueError, match="Session overlap"):
        require_disjoint_sessions(["race-001"], ["race-001"])
