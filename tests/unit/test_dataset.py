"""Tests for multi-session synthetic dataset generation."""

import pytest

from atp.generator.dataset import (
    generate_training_sessions,
)


def test_expected_number_of_laps() -> None:
    events = list(
        generate_training_sessions(
            session_count=2,
            laps_per_session=4,
        )
    )

    # 2 sessions * 3 drivers * 4 laps = 24 events.
    assert len(events) == 24

    assert all(event.event_type == "lap_completed" for event in events)

    session_ids = {
        event.telemetry.session_id for event in events if event.telemetry is not None
    }

    assert len(session_ids) == 2

    event_ids = [event.event_id for event in events]

    assert len(event_ids) == len(set(event_ids))


def test_dataset_is_reproducible() -> None:
    first = [
        event.model_dump()
        for event in generate_training_sessions(
            session_count=2,
            laps_per_session=4,
        )
    ]

    second = [
        event.model_dump()
        for event in generate_training_sessions(
            session_count=2,
            laps_per_session=4,
        )
    ]

    assert first == second


@pytest.mark.parametrize(
    "session_count,laps_per_session",
    [
        (0, 20),
        (2, 1),
    ],
)
def test_invalid_configuration_rejected(
    session_count: int,
    laps_per_session: int,
) -> None:
    with pytest.raises(ValueError):
        list(
            generate_training_sessions(
                session_count=session_count,
                laps_per_session=laps_per_session,
            )
        )


def test_dataset_seed_is_configurable() -> None:
    first = [
        event.model_dump()
        for event in generate_training_sessions(
            session_count=2,
            laps_per_session=4,
            seed=7,
        )
    ]
    second = [
        event.model_dump()
        for event in generate_training_sessions(
            session_count=2,
            laps_per_session=4,
            seed=7,
        )
    ]
    different = [
        event.model_dump()
        for event in generate_training_sessions(
            session_count=2,
            laps_per_session=4,
            seed=8,
        )
    ]

    assert first == second
    assert first != different


# What are we testing?
# Test	   Purpose
# Expected number of laps	Verify output completeness
# Unique  event IDs	Prevent duplicate records
# Multiple  session IDs	Ensure races can be distinguished
# Reproducibility	Same inputs produce the same events
# Invalid configurations	Reject impossible session settings

# We use only two sessions in the unit tests because they're sufficient to verify the logic and run quickly.
