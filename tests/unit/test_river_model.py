import pytest

from atp.model.features import make_features_v1
from atp.model.river_model import RiverLapTimeModel


def lap_record(lap_number: int = 1) -> dict:
    return {
        "lap_number": lap_number,
        "tyre_age_laps": lap_number - 1,
        "team_id": "spartans",
        "tyre_compound": "medium",
        "lap_time_s": 90.0 + lap_number * 0.1,
    }


def test_v1_features_use_only_prediction_time_fields() -> None:
    features = make_features_v1(lap_record())

    assert features["lap_number"] == 1.0
    assert features["team_spartans"] == 1.0
    assert features["team_vikings"] == 0.0
    assert features["tyre_medium"] == 1.0
    assert "lap_time_s" not in features


def test_model_prediction_and_incremental_update() -> None:
    model = RiverLapTimeModel().fit([lap_record(1), lap_record(2)])

    before = model.predict_one(lap_record(3))
    residual_error = model.update_one(lap_record(3))

    assert isinstance(before, float)
    assert isinstance(residual_error, float)


def test_update_requires_actual_lap_time() -> None:
    model = RiverLapTimeModel().fit([lap_record(), lap_record(2)])
    row = lap_record(3)
    row.pop("lap_time_s")

    with pytest.raises(ValueError):
        model.update_one(row)


def test_model_save_and_load_preserves_prediction(tmp_path) -> None:
    model = RiverLapTimeModel().fit([lap_record(1), lap_record(2)])
    path = tmp_path / "v1.pkl"
    model.save(path)

    loaded = RiverLapTimeModel.load(path)
    row = lap_record(3)

    assert loaded.predict_one(row) == pytest.approx(model.predict_one(row))
    assert loaded.baseline == model.baseline
