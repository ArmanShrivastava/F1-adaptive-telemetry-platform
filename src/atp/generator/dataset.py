
"""Generate reproducible synthetic racing sessions."""

from collections.abc import Iterator

from atp.generator.race_simulator import (
    DriverConfig,
    PitStop,
    RaceUpdate,
    simulate_race,
)


def generate_training_sessions(
    session_count: int = 60,
    laps_per_session: int = 20,
) -> Iterator[RaceUpdate]:
    """Generate lap and retirement events for multiple sessions."""

    if session_count < 1:
        raise ValueError("session_count must be positive")

    if laps_per_session < 2:
        raise ValueError(
            "laps_per_session must be at least 2"
        )

    for index in range(session_count):
        session_id = f"synthetic-{index:03d}"
#:03d means display the integer using at least three digits, adding zeros on the left if necessary.
        pit_lap = laps_per_session // 2

        fuel_required = laps_per_session * 0.7
        starting_fuel = fuel_required + 2.0

        drivers = [
            DriverConfig(
                team_id="spartans",
                driver_id="SP-01",
                starting_fuel_kg=(
                    starting_fuel + (index % 4) * 0.2
                ),
                base_lap_time_s=(
                    89.8 + (index % 5) * 0.12
                ),
                starting_tyre="medium",
                pit_stops=(
                    PitStop(
                        after_lap=pit_lap,
                        next_compound="hard",
                    ),
                ),
            ),
            DriverConfig(
                team_id="vikings",
                driver_id="VK-01",
                starting_fuel_kg=(
                    starting_fuel + (index % 4) * 0.3
                ),
                base_lap_time_s=(
                    90.1 + (index % 7) * 0.10
                ),
                starting_tyre="hard",
                pit_stops=(
                    PitStop(
                        after_lap=pit_lap,
                        next_compound="medium",
                    ),
                ),
            ),
            DriverConfig(
                team_id="levi",
                driver_id="LV-01",
                starting_fuel_kg=(
                    starting_fuel + (index % 4) * 0.25
                ),
                base_lap_time_s=(
                    89.9 + (index % 6) * 0.11
                ),
                starting_tyre="soft",
                pit_stops=(
                    PitStop(
                        after_lap=pit_lap,
                        next_compound="medium",
                    ),
                ),
            ),
        ]

        yield from simulate_race(
            drivers=drivers,
            session_id=session_id,
            num_laps=laps_per_session,
            seed=42,
        )
#Yield is used because it forwards every event produced by simulate_race() without building a large list first.