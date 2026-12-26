"""Generate and export the synthetic ML dataset."""

from pathlib import Path

from atp.generator.dataset import (
    generate_training_sessions,
)
from atp.generator.export import export_updates


def main() -> None:
    output_dir = Path("data/generated/ml-v1")

    updates = generate_training_sessions(
        session_count=60,
        laps_per_session=20,
        seed=42,
    )

    laps_path, events_path = export_updates(
        updates,
        output_dir,
    )

    print("ML dataset generated successfully!")
    print(f"CSV path: {laps_path}")
    print(f"JSONL path: {events_path}")


if __name__ == "__main__":
    main()
