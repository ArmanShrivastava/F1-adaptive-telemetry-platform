"""Tests for session-level dataset splitting."""

import pytest

from atp.model.split import split_sessions


def test_session_split_is_disjoint() -> None:
    sessions = [f"race-{i:03d}" for i in range(60)]

    train, test = split_sessions(sessions)

    assert len(train) == 48
    assert len(test) == 12
    assert train.isdisjoint(test)
    assert train | test == set(sessions)


def test_split_is_reproducible() -> None:
    sessions = ["race-003", "race-001", "race-002"]

    first = split_sessions(sessions, train_fraction=0.5)

    second = split_sessions(
        list(reversed(sessions)),
        train_fraction=0.5,
    )

    assert first == second


@pytest.mark.parametrize(
    "fraction",
    [0.0, 1.0, -0.1, 1.1],
)
def test_invalid_fraction_rejected(
    fraction: float,
) -> None:
    with pytest.raises(ValueError):
        split_sessions(
            ["race-001", "race-002"],
            train_fraction=fraction,
        )


# These tests verify that the data split is complete, reproducible and free of overlapping sessions.
