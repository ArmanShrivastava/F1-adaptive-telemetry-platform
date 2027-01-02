"""Test durable telemetry recovery across outages."""

import argparse
from pathlib import Path
from time import sleep

from atp.generator.race_simulator import (
    DriverConfig,
    simulate_race,
)
from atp.streaming.config import KafkaSettings
from atp.streaming.contracts import StreamingEvent
from atp.streaming.dispatcher import OutboxDispatcher
from atp.streaming.outbox import TelemetryOutbox


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "mode",
        choices=["generate", "dispatch", "status"],
    )

    parser.add_argument(
        "--session",
        required=True,
    )

    args = parser.parse_args()

    db_path = Path(
        f"data/generated/outbox/{args.session}.db"
    )

    if args.mode != "generate" and not db_path.exists():
        raise FileNotFoundError(db_path)

    if args.mode == "generate" and db_path.exists():
        raise FileExistsError(
            f"{db_path} already exists; choose a new session name"
        )

    outbox = TelemetryOutbox(db_path)

    try:
        if args.mode == "generate":
            drivers = [
                DriverConfig(
                    team_id="spartans",
                    driver_id="SP-01",
                ),
                DriverConfig(
                    team_id="vikings",
                    driver_id="VK-01",
                ),
                DriverConfig(
                    team_id="levi",
                    driver_id="LV-01",
                ),
            ]

            updates = simulate_race(
                drivers=drivers,
                session_id=args.session,
                num_laps=20,
            )

            for update in updates:
                event = StreamingEvent(
                    event_id=update.event_id,
                    session_id=args.session,
                    payload=update,
                )

                outbox.save(event)

        elif args.mode == "dispatch":
            dispatcher = OutboxDispatcher(
                outbox,
                KafkaSettings(),
            )

            while outbox.stats()["pending"] > 0:
                result = dispatcher.dispatch(limit=1)

                print(result, flush=True)

                if result["acknowledged"] == 0:
                    print(
                        "Dispatch paused. Events retained.",
                        flush=True,
                    )
                    break

                sleep(1)

        print("Database:", db_path)
        print("Final outbox:", outbox.stats())

    finally:
        outbox.close()


if __name__ == "__main__":
    main()
