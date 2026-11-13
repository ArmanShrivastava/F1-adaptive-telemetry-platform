
from collections.abc import Iterator

import numpy as np

from atp.schema import LapEvent, TeamId, TyreCompound

# Synthetic tyre degradation, seconds per lap of tyre age.
DEGRADATION_PER_LAP: dict[TyreCompound, float] = {
    "soft": 0.09,
    "medium": 0.06,
    "hard": 0.04,
}


def generate_laps(
    team_id: TeamId,
    session_id: str,
    num_laps: int = 20,
    seed: int = 42,
    tyre_compound: TyreCompound = "medium",
    cliff_after_lap: int | None = None,
) -> Iterator[LapEvent]:
    """Generate synthetic, reproducible lap telemetry."""

    if num_laps < 1:
        raise ValueError("num_laps must be at least 1")

    if cliff_after_lap is not None and cliff_after_lap < 1:
        raise ValueError("cliff_after_lap must be positive")

    rng = np.random.default_rng(seed)

    initial_fuel_kg = 70.0
    fuel_consumption_per_lap = 0.7
    base_lap_time_s = 90.0

    for lap_number in range(1, num_laps + 1):
        tyre_age = lap_number - 1

        fuel_kg = max(
            0.0,
            initial_fuel_kg
            - fuel_consumption_per_lap * tyre_age,
        )

        track_temperature = float(
            30.0 + rng.normal(0, 1.0)
        )

        degradation = (
            DEGRADATION_PER_LAP[tyre_compound] * tyre_age
        )

        fuel_penalty = 0.035 * fuel_kg

        temperature_penalty = (
            0.01 * abs(track_temperature - 30.0)
        )

        lap_time = (
            base_lap_time_s
            + degradation
            + fuel_penalty
            + temperature_penalty
        )

        if (
            cliff_after_lap is not None
            and tyre_age > cliff_after_lap
        ):
            lap_time += (
                0.3 * (tyre_age - cliff_after_lap)
            )

        lap_time += float(rng.normal(0, 0.15))

        yield LapEvent(
            event_id=f"{session_id}-{team_id}-{lap_number}",
            session_id=session_id,
            team_id=team_id,
            driver_id=f"{team_id}-driver-01",
            lap_number=lap_number,
            tyre_compound=tyre_compound,
            tyre_age_laps=tyre_age,
            fuel_kg=round(fuel_kg, 3),
            track_temperature_c=round(
                track_temperature, 3
            ),
            lap_time_s=round(lap_time, 3),
        )
