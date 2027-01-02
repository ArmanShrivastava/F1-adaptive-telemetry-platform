"""Broker-independent reliability tests for the outbox dispatcher."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from unittest.mock import Mock

import pytest

import atp.streaming.dispatcher as dispatcher_module
from atp.generator.race_simulator import DriverConfig, simulate_race
from atp.schema import TeamId
from atp.streaming.config import KafkaSettings
from atp.streaming.contracts import StreamingEvent
from atp.streaming.dispatcher import OutboxDispatcher
from atp.streaming.outbox import TelemetryOutbox

DeliveryOutcome = Literal["success", "failure"]


class FakeTelemetryProducer:
    """Queue events and run delivery callbacks only when flushed."""

    def __init__(
        self,
        on_delivered: Callable[[str], None] | None,
    ) -> None:
        self.on_delivered = on_delivered
        self.publish_calls: list[StreamingEvent] = []
        self.flush_calls = 0
        self.publish_errors: list[Exception | None] = []
        self.flush_errors: list[Exception] = []
        self.delivery_outcomes: list[DeliveryOutcome] = []
        self.flush_results: list[int] = []
        self.in_flight: list[StreamingEvent] = []
        self.submitted = 0
        self.delivered = 0
        self.failed = 0

    def publish(self, event: StreamingEvent) -> None:
        self.publish_calls.append(event)
        if self.publish_errors:
            error = self.publish_errors.pop(0)
            if error is not None:
                raise error

        self.submitted += 1
        self.in_flight.append(event)

    def flush(self) -> int:
        self.flush_calls += 1
        if self.flush_errors:
            raise self.flush_errors.pop(0)

        if self.delivery_outcomes and self.in_flight:
            outcome = self.delivery_outcomes.pop(0)
            event = self.in_flight.pop(0)
            if outcome == "success":
                self.delivered += 1
                if self.on_delivered is not None:
                    self.on_delivered(event.event_id)
            else:
                self.failed += 1

        if self.flush_results:
            return self.flush_results.pop(0)
        return len(self.in_flight)

    def stats(self) -> dict[str, int]:
        return {
            "submitted": self.submitted,
            "delivered": self.delivered,
            "failed": self.failed,
            "pending": self.submitted - self.delivered - self.failed,
        }


def _make_event(
    *,
    session_id: str = "dispatcher-test",
    team_id: TeamId = "spartans",
    driver_id: str = "SP-01",
    lap_number: int = 1,
) -> StreamingEvent:
    updates = list(
        simulate_race(
            drivers=[
                DriverConfig(
                    team_id=team_id,
                    driver_id=driver_id,
                )
            ],
            session_id=session_id,
            num_laps=lap_number,
            seed=42,
        )
    )
    update = updates[lap_number - 1]
    return StreamingEvent(
        event_id=update.event_id,
        session_id=session_id,
        payload=update,
    )


def _make_events(
    count: int,
    *,
    session_id: str = "dispatcher-test",
) -> list[StreamingEvent]:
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
def settings() -> KafkaSettings:
    return KafkaSettings(
        bootstrap_servers="broker-0:9092,broker-1:9092",
        topic="unit.race-events.v1",
        client_id="unit-test-dispatcher",
    )


@pytest.fixture
def fake_producer(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Mock, list[FakeTelemetryProducer]]:
    clients: list[FakeTelemetryProducer] = []

    def build_producer(
        _settings: KafkaSettings,
        *,
        on_delivered: Callable[[str], None] | None = None,
    ) -> FakeTelemetryProducer:
        client = FakeTelemetryProducer(on_delivered)
        clients.append(client)
        return client

    producer_constructor = Mock(side_effect=build_producer)
    monkeypatch.setattr(
        dispatcher_module,
        "TelemetryProducer",
        producer_constructor,
    )
    return producer_constructor, clients


@pytest.fixture
def sample_event() -> StreamingEvent:
    return _make_event()


def _new_dispatcher(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> tuple[OutboxDispatcher, FakeTelemetryProducer]:
    dispatcher = OutboxDispatcher(outbox, settings)
    return dispatcher, fake_producer[1][-1]


def test_d01_initializes_with_outbox_settings_and_acknowledgment_callback(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    producer_constructor, clients = fake_producer

    dispatcher = OutboxDispatcher(outbox, settings)

    assert dispatcher.outbox is outbox
    producer_constructor.assert_called_once_with(
        settings,
        on_delivered=dispatcher.acknowledge,
    )
    assert clients[0].on_delivered == dispatcher.acknowledge


def test_d02_empty_outbox_does_not_publish_or_flush(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)

    assert dispatcher.dispatch() == {
        "attempted": 0,
        "acknowledged": 0,
        "pending": 0,
    }
    assert client.publish_calls == []
    assert client.flush_calls == 0


def test_d03_successful_single_event_dispatch(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.append("success")

    result = dispatcher.dispatch()

    assert result == {"attempted": 1, "acknowledged": 1, "pending": 0}
    assert outbox.stats() == {"total": 1, "pending": 0, "sent": 1}
    assert client.publish_calls == [sample_event]
    assert client.flush_calls == 1


def test_d04_successful_batch_dispatch(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(4)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["success"] * len(events))

    result = dispatcher.dispatch()

    assert result == {"attempted": 4, "acknowledged": 4, "pending": 0}
    assert client.publish_calls == events
    assert outbox.stats() == {"total": 4, "pending": 0, "sent": 4}


def test_d05_dispatch_limit_leaves_remaining_events_pending(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(5)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["success", "success"])

    result = dispatcher.dispatch(limit=2)

    assert result == {"attempted": 2, "acknowledged": 2, "pending": 3}
    assert client.publish_calls == events[:2]
    assert outbox.pending() == events[2:]


def test_d06_publish_calls_follow_outbox_insertion_order(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = [
        _make_event(team_id="vikings", driver_id="VK-01"),
        _make_event(team_id="spartans", driver_id="SP-01"),
        _make_event(team_id="levi", driver_id="LV-01"),
    ]
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["success"] * len(events))

    result = dispatcher.dispatch()

    assert result["acknowledged"] == 3
    assert client.publish_calls == events


def test_d07_repeated_dispatch_does_not_republish_acknowledged_events(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(3)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["success"] * len(events))

    first_result = dispatcher.dispatch()
    published_after_first_dispatch = list(client.publish_calls)
    flushes_after_first_dispatch = client.flush_calls
    second_result = dispatcher.dispatch()

    assert first_result["acknowledged"] == 3
    assert second_result == {"attempted": 0, "acknowledged": 0, "pending": 0}
    assert client.publish_calls == published_after_first_dispatch
    assert client.flush_calls == flushes_after_first_dispatch


def test_d08_enqueue_timeout_stops_before_later_events(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(3)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.publish_errors.append(TimeoutError("queue wait expired"))

    result = dispatcher.dispatch()

    assert result == {"attempted": 1, "acknowledged": 0, "pending": 3}
    assert client.publish_calls == [events[0]]
    assert client.flush_calls == 0
    assert outbox.pending() == events


def test_d09_delivery_failure_keeps_event_pending_and_stops_batch(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(3)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.append("failure")

    result = dispatcher.dispatch()

    assert result == {"attempted": 1, "acknowledged": 0, "pending": 3}
    assert client.publish_calls == [events[0]]
    assert client.flush_calls == 1
    assert outbox.pending() == events


def test_d10_incomplete_flush_stops_batch_without_acknowledgment(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(3)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.flush_results.append(1)

    result = dispatcher.dispatch()

    assert result == {"attempted": 1, "acknowledged": 0, "pending": 3}
    assert client.publish_calls == [events[0]]
    assert client.in_flight == [events[0]]
    assert outbox.pending() == events


def test_d11_previous_outstanding_delivery_blocks_dispatch(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.publish(sample_event)

    with pytest.raises(RuntimeError, match="Previous deliveries are still pending"):
        dispatcher.dispatch()

    assert client.publish_calls == [sample_event]
    assert client.flush_calls == 0
    assert outbox.pending() == [sample_event]


def test_d12_partial_batch_success_stops_at_failed_event(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(5)
    for event in events:
        assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["success", "success", "failure"])

    result = dispatcher.dispatch()

    assert result == {"attempted": 3, "acknowledged": 2, "pending": 3}
    assert client.publish_calls == events[:3]
    assert outbox.pending() == events[2:]
    assert outbox.stats() == {"total": 5, "pending": 3, "sent": 2}


def test_d13_recovery_after_connection_restart_replays_only_pending_events(
    db_path: Path,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
) -> None:
    events = _make_events(5, session_id="dispatcher-restart")
    with _open_outbox(db_path) as first_outbox:
        for event in events:
            assert first_outbox.save(event) is True
        assert first_outbox.mark_sent(events[0].event_id) is True
        assert first_outbox.mark_sent(events[1].event_id) is True

    with _open_outbox(db_path) as reopened:
        assert reopened.stats() == {"total": 5, "pending": 3, "sent": 2}
        dispatcher, client = _new_dispatcher(reopened, settings, fake_producer)
        client.delivery_outcomes.extend(["success"] * 3)

        result = dispatcher.dispatch()

        assert result == {"attempted": 3, "acknowledged": 3, "pending": 0}
        assert client.publish_calls == events[2:]
        assert reopened.stats() == {"total": 5, "pending": 0, "sent": 5}


def test_d14_failed_delivery_retry_preserves_event_identity(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    sample_event: StreamingEvent,
) -> None:
    assert outbox.save(sample_event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.extend(["failure", "success"])

    failed_result = dispatcher.dispatch()
    retry_result = dispatcher.dispatch()

    first_attempt, retry_attempt = client.publish_calls
    assert failed_result == {"attempted": 1, "acknowledged": 0, "pending": 1}
    assert retry_result == {"attempted": 1, "acknowledged": 1, "pending": 0}
    assert first_attempt.event_id == retry_attempt.event_id == sample_event.event_id
    assert first_attempt.partition_key() == retry_attempt.partition_key()
    assert first_attempt.serialize() == retry_attempt.serialize()
    assert outbox.stats() == {"total": 1, "pending": 0, "sent": 1}


@pytest.mark.parametrize("limit", [0, -1])
def test_d15_invalid_limit_propagates_without_publishing(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    limit: int,
) -> None:
    event = _make_event()
    assert outbox.save(event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)

    with pytest.raises(ValueError, match="Limit must be positive"):
        dispatcher.dispatch(limit=limit)

    assert client.publish_calls == []
    assert client.flush_calls == 0
    assert outbox.pending() == [event]


def test_d16_acknowledgment_persistence_error_propagates(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    sample_event: StreamingEvent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert outbox.save(sample_event) is True
    mark_sent = Mock(side_effect=sqlite3.OperationalError("database write failed"))
    monkeypatch.setattr(outbox, "mark_sent", mark_sent)
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    client.delivery_outcomes.append("success")

    with pytest.raises(sqlite3.OperationalError, match="database write failed"):
        dispatcher.dispatch()

    mark_sent.assert_called_once_with(sample_event.event_id)
    assert client.delivered == 1
    assert client.stats()["pending"] == 0
    assert outbox.pending() == [sample_event]
    assert outbox.stats() == {"total": 1, "pending": 1, "sent": 0}


@pytest.mark.parametrize("stage", ["publish", "flush"])
def test_d17_unexpected_producer_exception_propagates(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    sample_event: StreamingEvent,
    stage: str,
) -> None:
    assert outbox.save(sample_event) is True
    dispatcher, client = _new_dispatcher(outbox, settings, fake_producer)
    if stage == "publish":
        client.publish_errors.append(RuntimeError("unexpected publish error"))
        expected_error = "unexpected publish error"
    else:
        client.flush_errors.append(RuntimeError("unexpected flush error"))
        expected_error = "unexpected flush error"

    with pytest.raises(RuntimeError, match=expected_error):
        dispatcher.dispatch()

    assert outbox.pending() == [sample_event]
    assert len(client.publish_calls) == 1


def test_d18_successful_delivery_without_ack_commit_can_replay_duplicate(
    db_path: Path,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    event = _make_event(session_id="dispatcher-ack-gap")
    with _open_outbox(db_path) as first_outbox:
        assert first_outbox.save(event) is True
        mark_sent = Mock(return_value=False)
        monkeypatch.setattr(first_outbox, "mark_sent", mark_sent)
        first_dispatcher, first_client = _new_dispatcher(
            first_outbox,
            settings,
            fake_producer,
        )
        first_client.delivery_outcomes.append("success")

        first_result = first_dispatcher.dispatch()

        assert first_result == {
            "attempted": 1,
            "acknowledged": 0,
            "pending": 1,
        }
        assert first_client.delivered == 1
        assert first_outbox.is_sent(event.event_id) is False
        assert first_outbox.pending() == [event]

    with _open_outbox(db_path) as reopened:
        assert reopened.stats() == {"total": 1, "pending": 1, "sent": 0}
        retry_dispatcher, retry_client = _new_dispatcher(
            reopened,
            settings,
            fake_producer,
        )
        retry_client.delivery_outcomes.append("success")

        retry_result = retry_dispatcher.dispatch()

        retry_event = retry_client.publish_calls[0]
        assert retry_result == {
            "attempted": 1,
            "acknowledged": 1,
            "pending": 0,
        }
        assert first_client.publish_calls[0].event_id == retry_event.event_id
        assert first_client.publish_calls[0].partition_key() == retry_event.partition_key()
        assert first_client.publish_calls[0].serialize() == retry_event.serialize()
        assert reopened.stats() == {"total": 1, "pending": 0, "sent": 1}


def test_unconfirmed_acknowledgment_stops_dispatch(
    outbox: TelemetryOutbox,
    settings: KafkaSettings,
    fake_producer: tuple[Mock, list[FakeTelemetryProducer]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = _make_event(session_id="ack-stop-first")
    second = _make_event(session_id="ack-stop-second")

    assert outbox.save(first) is True
    assert outbox.save(second) is True

    monkeypatch.setattr(
        outbox,
        "mark_sent",
        Mock(return_value=False),
    )

    dispatcher, client = _new_dispatcher(
        outbox,
        settings,
        fake_producer,
    )
    client.delivery_outcomes.append("success")

    result = dispatcher.dispatch()

    assert result == {
        "attempted": 1,
        "acknowledged": 0,
        "pending": 2,
    }
    assert client.delivered == 1
    assert client.publish_calls == [first]
    assert outbox.pending() == [first, second]
