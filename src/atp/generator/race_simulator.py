"""Reproducible, synthetic multi-driver motorsport race simulation.

This is a learning simulator; lap-time coefficients are invented, not real F1 data.
The original generator/telemetry.py remains unchanged.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from hashlib import blake2b
from itertools import zip_longest
from math import isfinite
from typing import Literal, Self

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from atp.schema import LapEvent, TeamId, TyreCompound

DEGRADATION_PER_LAP: dict[TyreCompound, float] = {
    "soft": 0.09,
    "medium": 0.06,
    "hard": 0.04,
}
PIT_LOSS_SECONDS = 22.0
FUEL_TOLERANCE_KG = 1e-9
VALID_TEAMS = ("spartans", "vikings", "levi")


@dataclass(frozen=True)
class PitStop:
    """Change tyres after completing this lap; no race refuelling."""

    after_lap: int
    next_compound: TyreCompound


@dataclass(frozen=True)
class DriverConfig:
    """Inputs for one driver. Runtime values are checked by simulate_race."""

    team_id: TeamId
    driver_id: str
    starting_fuel_kg: float = 14.0
    fuel_per_lap_kg: float = 0.7
    base_lap_time_s: float = 90.0
    starting_tyre: TyreCompound = "medium"
    pit_stops: tuple[PitStop, ...] = ()


class RaceUpdate(BaseModel):
    """An actual completed lap or a retirement; never a mix of both."""

    model_config = ConfigDict(extra="forbid")

    event_type: Literal["lap_completed", "retirement"]
    event_id: str = Field(min_length=1)
    team_id: TeamId
    driver_id: str = Field(min_length=1)
    lap_number: int = Field(ge=1)
    telemetry: LapEvent | None = None
    pit_stop: bool = False
    retirement_reason: str | None = None

    @model_validator(mode="after")
    def validate_event(self) -> Self:
        if self.event_type == "lap_completed":
            if self.telemetry is None:
                raise ValueError("Completed laps require telemetry")
            if self.telemetry.lap_time_s is None:
                raise ValueError("Completed laps require an actual lap time")
            if self.retirement_reason is not None:
                raise ValueError("Completed laps cannot have a retirement reason")
            lap = self.telemetry
            if (
                lap.event_id != self.event_id
                or lap.team_id != self.team_id
                or lap.driver_id != self.driver_id
                or lap.lap_number != self.lap_number
            ):
                raise ValueError("RaceUpdate and telemetry identities must match")
        else:
            if self.telemetry is not None:
                raise ValueError("Retirements cannot include completed-lap telemetry")
            if self.pit_stop:
                raise ValueError("Retirements cannot include a pit stop")
            if not self.retirement_reason:
                raise ValueError("Retirements require a reason")
        return self


def _validate_driver(driver: DriverConfig, num_laps: int) -> None:
    if driver.team_id not in VALID_TEAMS or not driver.driver_id.strip():
        raise ValueError("Driver requires a valid team and nonempty ID")

    values = (
        driver.starting_fuel_kg,
        driver.fuel_per_lap_kg,
        driver.base_lap_time_s,
    )
    if not all(isfinite(value) for value in values):
        raise ValueError("Fuel and base lap time must be finite")
    if (
        driver.starting_fuel_kg < 0
        or driver.fuel_per_lap_kg <= 0
        or driver.base_lap_time_s <= 0
    ):
        raise ValueError("Fuel must be nonnegative; consumption and lap time positive")
    if driver.starting_tyre not in DEGRADATION_PER_LAP:
        raise ValueError("Invalid starting tyre")

    scheduled_laps: set[int] = set()
    for stop in driver.pit_stops:
        if not 1 <= stop.after_lap <= num_laps:
            raise ValueError("Pit stop lap must be in the session range")
        if stop.after_lap in scheduled_laps:
            raise ValueError("Cannot schedule two stops after one lap")
        if stop.next_compound not in DEGRADATION_PER_LAP:
            raise ValueError("Invalid pit stop tyre compound")
        scheduled_laps.add(stop.after_lap)


def _driver_seed(seed: int, session_id: str, driver: DriverConfig) -> int:
    """Stable per-driver seed, independent of the input driver order."""

    text = f"{seed}|{session_id}|{driver.team_id}|{driver.driver_id}"
    return int.from_bytes(blake2b(text.encode(), digest_size=8).digest(), "big")


def _simulate_driver(
    driver: DriverConfig,
    session_id: str,
    num_laps: int,
    seed: int,
) -> Iterator[RaceUpdate]:
    rng = np.random.default_rng(_driver_seed(seed, session_id, driver))
    fuel_kg = driver.starting_fuel_kg
    tyre = driver.starting_tyre
    tyre_age = 0
    pit_schedule = {
        stop.after_lap: stop.next_compound for stop in driver.pit_stops
    }

    for lap_number in range(1, num_laps + 1):
        event_id = f"{session_id}-{driver.team_id}-{driver.driver_id}-{lap_number}"

        # A driver must have enough fuel *before* beginning the next lap.
        if fuel_kg + FUEL_TOLERANCE_KG < driver.fuel_per_lap_kg:
            yield RaceUpdate(
                event_type="retirement",
                event_id=f"{event_id}-retirement",
                team_id=driver.team_id,
                driver_id=driver.driver_id,
                lap_number=lap_number,
                retirement_reason="fuel_exhausted",
            )
            break

        track_temp_c = float(30.0 + rng.normal(0, 1.0))
        noise_s = float(rng.normal(0, 0.15))
        pit_stop = lap_number in pit_schedule

        # Use the fuel and tyre state *at the start* of this lap.
        lap_time_s = (
            driver.base_lap_time_s
            + DEGRADATION_PER_LAP[tyre] * tyre_age
            + 0.035 * fuel_kg
            + 0.01 * abs(track_temp_c - 30.0)
            + noise_s
        )
        if pit_stop:
            # Stop happens at the end of the lap; loss is charged to that lap.
            lap_time_s += PIT_LOSS_SECONDS

        fuel_kg = max(0.0, fuel_kg - driver.fuel_per_lap_kg)
        telemetry = LapEvent(
            event_id=event_id,
            session_id=session_id,
            team_id=driver.team_id,
            driver_id=driver.driver_id,
            lap_number=lap_number,
            tyre_compound=tyre,
            tyre_age_laps=tyre_age,
            fuel_kg=round(fuel_kg, 3),
            track_temperature_c=round(track_temp_c, 3),
            lap_time_s=round(lap_time_s, 3),
        )
        yield RaceUpdate(
            event_type="lap_completed",
            event_id=event_id,
            team_id=driver.team_id,
            driver_id=driver.driver_id,
            lap_number=lap_number,
            telemetry=telemetry,
            pit_stop=pit_stop,
        )

        if pit_stop:
            tyre = pit_schedule[lap_number]
            tyre_age = 0
        else:
            tyre_age += 1


def simulate_race(
    drivers: Sequence[DriverConfig],
    session_id: str = "race-001",
    num_laps: int = 20,
    seed: int = 42,
) -> Iterator[RaceUpdate]:
    """Interleave drivers by lap round (not actual event timestamp)."""

    if num_laps < 1:
        raise ValueError("num_laps must be positive")
    if not session_id.strip():
        raise ValueError("session_id cannot be empty")
    if not drivers:
        raise ValueError("At least one driver is required")

    identities = [(driver.team_id, driver.driver_id) for driver in drivers]
    if len(identities) != len(set(identities)):
        raise ValueError("Driver identities must be unique within a race")
    for driver in drivers:
        _validate_driver(driver, num_laps)

    streams = [
        _simulate_driver(driver, session_id, num_laps, seed) for driver in drivers
    ]
    for batch in zip_longest(*streams):
        for update in batch:
            if update is not None:
                yield update