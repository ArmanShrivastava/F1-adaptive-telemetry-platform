# This code is the export runner for our Adaptive Telemetry AI Cloud project. It connects the race simulator we built earlier to the CSV and JSONL exporter.

# Previously, we had three separate components:
# 1. schema.py — Defines and validates telemetry data.
# 2. race_simulator.py — Generates simulated race events.
# 3. export.py — Saves those events into files.
# This new script connects them and runs the complete workflow.

from pathlib import Path

from atp.generator.export import export_updates
from atp.generator.race_simulator import (
    DriverConfig,
    PitStop,
    simulate_race,
)


def main() -> None:
    drivers = [
        DriverConfig(
            team_id="spartans",
            driver_id="SP-01",
            starting_fuel_kg=10.0,
            starting_tyre="medium",
            pit_stops=(
                PitStop(after_lap=5, next_compound="hard"),
            ),
        ),
        DriverConfig(
            team_id="vikings",
            driver_id="VK-01",
            starting_fuel_kg=3.0,
            starting_tyre="hard",
        ),
        DriverConfig(
            team_id="levi",
            driver_id="LV-01",
            starting_fuel_kg=10.0,
            starting_tyre="soft",
            pit_stops=(
                PitStop(after_lap=7, next_compound="medium"),
            ),
        ),
    ]

    updates = simulate_race(
        drivers=drivers,
        session_id="race-demo-001",
        num_laps=12,
        seed=42,
    )

    laps_path, events_path = export_updates(
        updates,
        Path("data/generated/race-demo-001"),
    )

    print(f"Lap data: {laps_path}")
    print(f"Event data: {events_path}")


if __name__ == "__main__":
    main()
