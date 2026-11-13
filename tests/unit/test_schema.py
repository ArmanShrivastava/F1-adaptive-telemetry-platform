import pytest
from pydantic import ValidationError

from atp.schema import LapEvent


def valid_payload():
    return {
        "event_id": "sp-001-005",
        "session_id": "race-001",
        "team_id": "spartans",
        "driver_id": "driver-01",
        "lap_number": 5,
        "tyre_compound": "medium",
        "tyre_age_laps": 4,
        "fuel_kg": 65.5,
        "track_temperature_c": 32.0,
        "lap_time_s": 92.5,
    }


def test_valid_event():
    event = LapEvent.model_validate(valid_payload())

    assert event.team_id == "spartans"
    assert event.lap_number == 5


def test_negative_tyre_age_rejected():
    payload = valid_payload()
    payload["tyre_age_laps"] = -2

    with pytest.raises(ValidationError):
        LapEvent.model_validate(payload)


def test_unknown_team_rejected():
    payload = valid_payload()
    payload["team_id"] = "unknown"

    with pytest.raises(ValidationError):
        LapEvent.model_validate(payload)


def test_negative_lap_time_rejected():
    payload = valid_payload()
    payload["lap_time_s"] = -90.0

    with pytest.raises(ValidationError):
        LapEvent.model_validate(payload)


def test_extra_field_rejected():
    payload = valid_payload()
    payload["unrecognized"] = "value"

    with pytest.raises(ValidationError):
        LapEvent.model_validate(payload)
