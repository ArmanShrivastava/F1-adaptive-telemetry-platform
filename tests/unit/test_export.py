
import csv
import json
from pathlib import Path

from atp.generator.export import export_updates
from atp.generator.race_simulator import (
    DriverConfig,
    simulate_race,
)


def test_export_preserves_laps_and_retirement(
    tmp_path: Path,
) -> None:
    drivers = [
        DriverConfig(
            team_id="spartans",
            driver_id="SP-01",
            starting_fuel_kg=3.0,
        ),
        DriverConfig(
            team_id="vikings",
            driver_id="VK-01",
            starting_fuel_kg=0.7,
        ),
    ]

    laps_path, events_path = export_updates(
        simulate_race(drivers, num_laps=3),
        tmp_path,
    )

    with laps_path.open(
        newline="", encoding="utf-8"
    ) as file:
        laps = list(csv.DictReader(file))

    with events_path.open(encoding="utf-8") as file:
        events = [
            json.loads(line)
            for line in file
        ]

    assert len(laps) == 4
    assert len(events) == 5

    assert sum(
        event["event_type"] == "retirement"
        for event in events
    ) == 1
