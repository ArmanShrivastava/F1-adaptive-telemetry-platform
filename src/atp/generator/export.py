# Why two files?
# File	Contains	Future use
# laps.csv	Completed-lap telemetry, including lap times, fuel, tyres and pit stops	ML model training, analysis, evaluation
# events.jsonl	Every RaceUpdate, including completed laps and retirements	Event replay, debugging, integration testing


"""Export synthetic race events to CSV and JSONL."""

import csv
from collections.abc import Iterable
from pathlib import Path

from atp.generator.race_simulator import RaceUpdate

LAP_COLUMNS = [
    "schema_version",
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
    "pit_stop",
]


def export_updates(
    updates: Iterable[RaceUpdate],
    output_dir: Path,
) -> tuple[Path, Path]:
    """Write completed laps to CSV and all events to JSONL."""

    output_dir.mkdir(parents=True, exist_ok=True)

    laps_path = output_dir / "laps.csv"
    events_path = output_dir / "events.jsonl"

    with (
        laps_path.open("w", newline="", encoding="utf-8") as csv_file,
        events_path.open("w", encoding="utf-8") as jsonl_file,
    ):
        writer = csv.DictWriter(
            csv_file,
            fieldnames=LAP_COLUMNS,
        )
        writer.writeheader()

        for update in updates:
            jsonl_file.write(
                update.model_dump_json() + "\n"
            )

            if update.event_type == "lap_completed":
                lap = update.telemetry

                if lap is None:
                    raise ValueError(
                        "Completed lap has no telemetry"
                    )

                writer.writerow(
                    {
                        **lap.model_dump(),
                        "pit_stop": update.pit_stop,
                    }
                )

    return laps_path, events_path
