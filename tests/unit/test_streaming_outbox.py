"""Unit tests for the persistent SQLite telemetry outbox."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from atp.generator.race_simulator import DriverConfig, simulate_race
from atp.schema import TeamId
from atp.streaming.contracts import StreamingEvent
from atp.streaming.outbox import TelemetryOutbox


def _make_event(
    *,
    session_id: str = "outbox-test",
    team_id: TeamId = "spartans",
    driver_id: str = "SP-01",
    lap_number: int = 1,
    seed: int = 42,
    base_lap_time_s: float = 90.0,
) -> StreamingEvent:
    updates = list(
        simulate_race(
            drivers=[
                DriverConfig(
                    team_id=team_id,
                    driver_id=driver_id,
                    base_lap_time_s=base_lap_time_s,
                )
            ],
            session_id=session_id,
            num_laps=lap_number,
            seed=seed,
        )
    )
    update = updates[lap_number - 1]
    return StreamingEvent(
        event_id=update.event_id,
        session_id=session_id,
        payload=update,
    )


def _make_events(count: int, *, session_id: str = "outbox-test") -> list[StreamingEvent]:
    return [
        _make_event(
            session_id=session_id,
            lap_number=lap_number,
        )
        for lap_number in range(1, count + 1)
    ]


@contextmanager
def _open_outbox(db_path: Path) -> Iterator[TelemetryOutbox]:
    outbox = TelemetryOutbox(db_path)
    try:
        yield outbox
    finally:
        outbox.close()


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "outbox.sqlite"


@pytest.fixture
def outbox(db_path: Path) -> Iterator[TelemetryOutbox]:
    with _open_outbox(db_path) as instance:
        yield instance


@pytest.fixture
def sample_event() -> StreamingEvent:
    return _make_event()


def test_t01_database_initialization(
    db_path: Path,
    outbox: TelemetryOutbox,
) -> None:
    assert db_path.is_file()
    assert outbox.stats() == {"total": 0, "pending": 0, "sent": 0}


def test_t02_parent_directory_creation(tmp_path: Path) -> None:
    db_path = tmp_path / "nested" / "outbox" / "events.sqlite"
    assert not db_path.parent.exists()

    with _open_outbox(db_path):
        assert db_path.parent.is_dir()
        assert db_path.is_file()


def test_t03_event_persistence(
    outbox: TelemetryOutbox,
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True
    assert outbox.stats() == {"total": 1, "pending": 1, "sent": 0}


def test_t04_duplicate_insertion_prevention(
    outbox: TelemetryOutbox,
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True
    assert outbox.save(sample_event) is False

    record_count = outbox.connection.execute(
        "SELECT COUNT(*) FROM outbox"
    ).fetchone()[0]
    assert record_count == 1


def test_t05_duplicate_identity_with_different_payload_keeps_original(
    outbox: TelemetryOutbox,
) -> None:
    """Conflicting payloads are silently ignored when their event IDs already exist."""
    original = _make_event(base_lap_time_s=90.0)
    conflicting = _make_event(base_lap_time_s=91.0)
    assert original.event_id == conflicting.event_id
    assert original.payload != conflicting.payload

    assert outbox.save(original) is True
    assert outbox.save(conflicting) is False
    assert outbox.pending() == [original]
    assert outbox.pending()[0] != conflicting


def test_t06_persistence_across_connection_restart(db_path: Path) -> None:
    events = _make_events(4)

    with _open_outbox(db_path) as first_connection:
        for event in events:
            assert first_connection.save(event) is True

    with _open_outbox(db_path) as reopened:
        restored = reopened.pending()
        assert [event.event_id for event in restored] == [
            event.event_id for event in events
        ]
        assert [event.serialize() for event in restored] == [
            event.serialize() for event in events
        ]


def test_t07_replay_follows_insertion_order_not_alphabetical_order(
    outbox: TelemetryOutbox,
) -> None:
    events = [
        _make_event(team_id="vikings", driver_id="VK-01"),
        _make_event(team_id="spartans", driver_id="SP-01"),
        _make_event(team_id="levi", driver_id="LV-01"),
    ]
    for event in events:
        assert outbox.save(event) is True

    pending_ids = [event.event_id for event in outbox.pending()]
    expected_ids = [event.event_id for event in events]
    assert pending_ids == expected_ids
    assert pending_ids != sorted(pending_ids)


def test_t08_pending_limit_does_not_change_database_state(
    outbox: TelemetryOutbox,
) -> None:
    events = _make_events(5)
    for event in events:
        assert outbox.save(event) is True

    original_stats = outbox.stats()
    limited = outbox.pending(limit=2)

    assert [event.event_id for event in limited] == [
        event.event_id for event in events[:2]
    ]
    assert outbox.stats() == original_stats
    assert outbox.pending() == events


@pytest.mark.parametrize("limit", [0, -1])
def test_t09_invalid_pending_limit_is_rejected(
    outbox: TelemetryOutbox,
    limit: int,
) -> None:
    with pytest.raises(ValueError, match="Limit must be positive"):
        outbox.pending(limit=limit)


def test_t10_successful_acknowledgment(
    outbox: TelemetryOutbox,
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True

    assert outbox.mark_sent(sample_event.event_id) is True
    assert outbox.stats() == {"total": 1, "pending": 0, "sent": 1}
    assert outbox.pending() == []


def test_t11_repeated_acknowledgment_is_idempotent(
    outbox: TelemetryOutbox,
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True

    assert outbox.mark_sent(sample_event.event_id) is True
    assert outbox.mark_sent(sample_event.event_id) is False
    assert outbox.stats() == {"total": 1, "pending": 0, "sent": 1}


def test_t12_unknown_event_acknowledgment_changes_nothing(
    outbox: TelemetryOutbox,
) -> None:
    assert outbox.mark_sent("missing-event") is False
    assert outbox.stats() == {"total": 0, "pending": 0, "sent": 0}
    assert outbox.pending() == []


def test_t13_mixed_pending_and_sent_events(
    outbox: TelemetryOutbox,
) -> None:
    events = _make_events(5)
    for event in events:
        assert outbox.save(event) is True

    assert outbox.mark_sent(events[1].event_id) is True
    assert outbox.mark_sent(events[3].event_id) is True

    assert outbox.stats() == {"total": 5, "pending": 3, "sent": 2}
    assert outbox.pending() == [events[0], events[2], events[4]]


def test_t14_acknowledgment_survives_connection_restart(db_path: Path) -> None:
    events = _make_events(4)

    with _open_outbox(db_path) as first_connection:
        for event in events:
            assert first_connection.save(event) is True
        assert first_connection.mark_sent(events[0].event_id) is True
        assert first_connection.mark_sent(events[2].event_id) is True

    with _open_outbox(db_path) as reopened:
        assert reopened.stats() == {"total": 4, "pending": 2, "sent": 2}
        assert reopened.pending() == [events[1], events[3]]


def test_t15_partial_dispatch_recovery_returns_remaining_events(
    db_path: Path,
) -> None:
    events = _make_events(10)

    with _open_outbox(db_path) as first_connection:
        for event in events:
            assert first_connection.save(event) is True
        for event in events[:4]:
            assert first_connection.mark_sent(event.event_id) is True

    with _open_outbox(db_path) as reopened:
        assert reopened.stats() == {"total": 10, "pending": 6, "sent": 4}
        assert reopened.pending() == events[4:]


def test_t16_payload_partition_key_and_stored_bytes_are_preserved(
    outbox: TelemetryOutbox,
) -> None:
    events = [
        _make_event(team_id="spartans", driver_id="SP-01"),
        _make_event(team_id="vikings", driver_id="VK-01"),
        _make_event(team_id="levi", driver_id="LV-01"),
    ]
    for event in events:
        assert outbox.save(event) is True

    raw_rows = outbox.connection.execute(
        """
        SELECT event_id, partition_key, payload
        FROM outbox
        ORDER BY sequence_id
        """
    ).fetchall()
    assert raw_rows == [
        (event.event_id, event.partition_key(), event.serialize())
        for event in events
    ]

    restored = outbox.pending()
    assert [event.event_id for event in restored] == [
        event.event_id for event in events
    ]
    assert [event.session_id for event in restored] == [
        event.session_id for event in events
    ]
    assert [event.payload for event in restored] == [
        event.payload for event in events
    ]
    assert [event.schema_version for event in restored] == [
        event.schema_version for event in events
    ]
    assert [event.published_at for event in restored] == [
        event.published_at for event in events
    ]
    assert [event.partition_key() for event in restored] == [
        event.partition_key() for event in events
    ]
    assert [event.serialize() for event in restored] == [
        event.serialize() for event in events
    ]


def test_t17_sqlite_durability_pragmas(outbox: TelemetryOutbox) -> None:
    journal_mode = outbox.connection.execute(
        "PRAGMA journal_mode"
    ).fetchone()[0]
    synchronous = outbox.connection.execute(
        "PRAGMA synchronous"
    ).fetchone()[0]

    assert journal_mode.lower() == "wal"
    assert synchronous == 2


def test_persistent_acknowledgment_lookup(tmp_path) -> None:
    from atp.generator.race_simulator import DriverConfig, simulate_race
    from atp.streaming.contracts import StreamingEvent
    from atp.streaming.outbox import TelemetryOutbox

    update = next(
        simulate_race(
            drivers=[
                DriverConfig(
                    team_id="spartans",
                    driver_id="SP-01",
                )
            ],
            session_id="ack-lookup",
            num_laps=1,
        )
    )

    event = StreamingEvent(
        event_id=update.event_id,
        session_id="ack-lookup",
        payload=update,
    )

    db_path = tmp_path / "ack-lookup.db"
    outbox = TelemetryOutbox(db_path)

    try:
        assert outbox.is_sent("unknown-event") is False
        assert outbox.save(event) is True
        assert outbox.is_sent(event.event_id) is False
        assert outbox.mark_sent(event.event_id) is True
        assert outbox.is_sent(event.event_id) is True
        assert outbox.mark_sent(event.event_id) is False
        assert outbox.is_sent(event.event_id) is True
    finally:
        outbox.close()

    reopened = TelemetryOutbox(db_path)
    try:
        assert reopened.is_sent(event.event_id) is True
    finally:
        reopened.close()
