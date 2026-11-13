
import pytest
from pydantic import ValidationError

from atp.generator.race_simulator import (
    DriverConfig,
    PitStop,
    RaceUpdate,
    simulate_race,
)


def test_completed_lap_requires_telemetry():
    with pytest.raises(ValidationError):
        RaceUpdate(
            event_type="lap_completed",
            event_id="event-001",
            team_id="spartans",
            driver_id="d1",
            lap_number=1,
        )


def test_exact_fuel_boundary():
    driver = DriverConfig(
        team_id="vikings",
        driver_id="d1",
        starting_fuel_kg=1.4,
        fuel_per_lap_kg=0.7,
    )

    updates = list(
        simulate_race([driver], num_laps=4)
    )

    assert [u.event_type for u in updates] == [
        "lap_completed",
        "lap_completed",
        "retirement",
    ]

    assert updates[-1].lap_number == 3


@pytest.mark.parametrize(
    "invalid_fuel",
    [float("nan"), float("inf"), float("-inf")],
)
def test_non_finite_fuel_rejected(invalid_fuel):
    driver = DriverConfig(
        team_id="levi",
        driver_id="d1",
        starting_fuel_kg=invalid_fuel,
    )

    with pytest.raises(ValueError):
        list(simulate_race([driver], num_laps=3))


def test_pit_stop_skipped_after_retirement():
    driver = DriverConfig(
        team_id="spartans",
        driver_id="d1",
        starting_fuel_kg=0.7,
        pit_stops=(
            PitStop(after_lap=3, next_compound="hard"),
        ),
    )

    updates = list(simulate_race([driver], num_laps=5))

    assert updates[-1].event_type == "retirement"
    assert not any(u.pit_stop for u in updates)


def test_event_ids_are_unique():
    drivers = [
        DriverConfig("spartans", "d1"),
        DriverConfig("vikings", "d1"),
        DriverConfig("levi", "d1"),
    ]

    updates = list(
        simulate_race(drivers, num_laps=5)
    )

    event_ids = [u.event_id for u in updates]

    assert len(event_ids) == len(set(event_ids))


def test_multi_driver_interleaving():
    drivers = [
        DriverConfig("spartans", "d1"),
        DriverConfig("vikings", "d1"),
        DriverConfig("levi", "d1"),
    ]

    updates = list(
        simulate_race(drivers, num_laps=2)
    )

    assert [u.team_id for u in updates] == [
        "spartans",
        "vikings",
        "levi",
        "spartans",
        "vikings",
        "levi",
    ]


def test_simulation_is_reproducible():
    drivers = [
        DriverConfig("spartans", "d1"),
        DriverConfig("vikings", "d1"),
    ]

    first = [
        update.model_dump()
        for update in simulate_race(drivers, num_laps=5, seed=42)
    ]
    second = [
        update.model_dump()
        for update in simulate_race(drivers, num_laps=5, seed=42)
    ]

    assert first == second


def test_pit_stop_penalty_and_tyre_change():
    baseline = DriverConfig("spartans", "d1")

    with_stop = DriverConfig(
        "spartans",
        "d1",
        pit_stops=(
            PitStop(after_lap=3, next_compound="hard"),
        ),
    )

    normal = list(simulate_race([baseline], num_laps=5))
    pitted = list(simulate_race([with_stop], num_laps=5))

    normal_lap = normal[2].telemetry
    pit_lap = pitted[2].telemetry
    next_lap = pitted[3].telemetry

    assert normal_lap is not None
    assert pit_lap is not None
    assert next_lap is not None

    assert pitted[2].pit_stop is True
    assert pit_lap.lap_time_s == pytest.approx(
        normal_lap.lap_time_s + 22.0
    )

    assert next_lap.tyre_compound == "hard"
    assert next_lap.tyre_age_laps == 0


def test_retirement_does_not_stop_other_drivers():
    drivers = [
        DriverConfig(
            "vikings",
            "d1",
            starting_fuel_kg=0.7,
        ),
        DriverConfig(
            "levi",
            "d1",
            starting_fuel_kg=14.0,
        ),
    ]

    updates = list(simulate_race(drivers, num_laps=5))

    vikings = [u for u in updates if u.team_id == "vikings"]
    levi = [u for u in updates if u.team_id == "levi"]

    assert len(vikings) == 2
    assert vikings[-1].event_type == "retirement"

    assert len(levi) == 5
    assert all(u.event_type == "lap_completed" for u in levi)


def test_driver_order_does_not_change_telemetry():
    drivers = [
        DriverConfig("spartans", "d1"),
        DriverConfig("vikings", "d1"),
        DriverConfig("levi", "d1"),
    ]

    first = list(simulate_race(drivers, num_laps=5, seed=42))
    reordered = list(
        simulate_race(
            list(reversed(drivers)),
            num_laps=5,
            seed=42,
        )
    )

    first_by_id = {
        update.event_id: update.model_dump()
        for update in first
    }

    reordered_by_id = {
        update.event_id: update.model_dump()
        for update in reordered
    }

    assert first_by_id == reordered_by_id
