"""Broker-independent tests for the telemetry Kafka producer."""

import sqlite3
from collections.abc import Callable
from unittest.mock import Mock

import pytest
from confluent_kafka import KafkaError, Message

import atp.streaming.producer as producer_module
from atp.generator.race_simulator import DriverConfig, simulate_race
from atp.streaming.config import KafkaSettings
from atp.streaming.contracts import StreamingEvent
from atp.streaming.producer import TelemetryProducer

DeliveryCallback = Callable[[KafkaError | None, Message], None]


class FakeKafkaProducer:
    """Record producer calls and deliver callbacks only when polled."""

    def __init__(self) -> None:
        self.produce_calls: list[
            tuple[str, bytes, bytes, DeliveryCallback]
        ] = []
        self.poll_calls: list[float] = []
        self.flush_calls: list[float] = []
        self.enqueue_errors: list[Exception | None] = []
        self.delivery_callbacks: list[DeliveryCallback] = []
        self.delivery_results: list[tuple[KafkaError | None, Message]] = []
        self.flush_result = 0

    def produce(
        self,
        *,
        topic: str,
        key: bytes,
        value: bytes,
        callback: DeliveryCallback,
    ) -> None:
        self.produce_calls.append((topic, key, value, callback))
        if self.enqueue_errors:
            error = self.enqueue_errors.pop(0)
            if error is not None:
                raise error
        self.delivery_callbacks.append(callback)

    def poll(self, timeout: float) -> int:
        self.poll_calls.append(timeout)
        if self.delivery_results and self.delivery_callbacks:
            callback = self.delivery_callbacks.pop(0)
            error, message = self.delivery_results.pop(0)
            callback(error, message)
            return 1
        return 0

    def flush(self, timeout: float) -> int:
        self.flush_calls.append(timeout)
        while self.delivery_results and self.delivery_callbacks:
            self.poll(0)
        return self.flush_result


def _make_events(
    count: int,
    *,
    session_id: str = "producer-test",
) -> list[StreamingEvent]:
    updates = simulate_race(
        drivers=[
            DriverConfig(
                team_id="spartans",
                driver_id="SP-01",
            )
        ],
        session_id=session_id,
        num_laps=count,
        seed=42,
    )
    return [
        StreamingEvent(
            event_id=update.event_id,
            session_id=session_id,
            payload=update,
        )
        for update in updates
    ]


def _message() -> Message:
    message = Mock(spec=Message)
    message.topic.return_value = "f1.race-events.v1"
    message.partition.return_value = 1
    message.offset.return_value = 12
    return message


@pytest.fixture
def settings() -> KafkaSettings:
    return KafkaSettings(
        bootstrap_servers="broker-0:9092,broker-1:9092",
        topic="unit.race-events.v1",
        client_id="unit-test-producer",
    )


@pytest.fixture
def fake_producer(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Mock, FakeKafkaProducer]:
    client = FakeKafkaProducer()
    producer_constructor = Mock(return_value=client)
    monkeypatch.setattr(producer_module, "Producer", producer_constructor)
    return producer_constructor, client


@pytest.fixture
def event() -> StreamingEvent:
    return _make_events(1)[0]


def test_p01_initializes_kafka_client_and_counters(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
) -> None:
    producer_constructor, _ = fake_producer

    producer = TelemetryProducer(settings)

    producer_constructor.assert_called_once_with(settings.producer_config())
    assert producer.stats() == {
        "submitted": 0,
        "delivered": 0,
        "failed": 0,
        "pending": 0,
        "buffer_full_count": 0,
        "enqueue_timeouts": 0,
    }


def test_p02_submits_topic_key_payload_and_callback(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)

    producer.publish(event)

    topic, key, value, callback = client.produce_calls[0]
    assert topic == settings.topic
    assert key == event.partition_key()
    assert value == event.serialize()
    assert callable(callback)
    assert producer.submitted == 1
    assert client.poll_calls == [0]


def test_p03_enqueue_does_not_count_as_delivery(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)

    producer.publish(event)

    assert len(client.delivery_callbacks) == 1
    assert producer.stats()["submitted"] == 1
    assert producer.stats()["delivered"] == 0
    assert producer.stats()["pending"] == 1


def test_p04_successful_delivery_updates_counter_and_notifies_caller(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    delivered_ids: list[str] = []
    producer = TelemetryProducer(settings, on_delivered=delivered_ids.append)
    producer.publish(event)

    client.delivery_results.append((None, _message()))
    client.poll(0)

    assert producer.delivered == 1
    assert producer.stats()["pending"] == 0
    assert delivered_ids == [event.event_id]


def test_p05_failed_delivery_does_not_notify_success_handler(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    delivered_ids: list[str] = []
    producer = TelemetryProducer(settings, on_delivered=delivered_ids.append)
    producer.publish(event)

    error = KafkaError(KafkaError._ALL_BROKERS_DOWN)
    client.delivery_results.append((error, _message()))
    client.poll(0)

    assert producer.failed == 1
    assert producer.delivered == 0
    assert producer.stats()["pending"] == 0
    assert delivered_ids == []


def test_p06_successful_delivery_without_optional_handler(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)
    producer.publish(event)

    client.delivery_results.append((None, _message()))
    client.poll(0)

    assert producer.delivered == 1
    assert producer.failed == 0
    assert producer.stats()["pending"] == 0


def test_p07_retries_after_temporary_buffer_saturation(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, client = fake_producer
    client.enqueue_errors.append(BufferError("queue full"))
    monotonic_values = iter([10.0, 10.05])
    monkeypatch.setattr(
        producer_module,
        "monotonic",
        lambda: next(monotonic_values),
    )
    producer = TelemetryProducer(settings)

    producer.publish(event)

    assert len(client.produce_calls) == 2
    assert client.poll_calls == [0.1, 0]
    assert producer.buffer_full_count == 1
    assert producer.submitted == 1


def test_p08_repeated_saturation_retries_same_message_once(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, client = fake_producer
    client.enqueue_errors.extend(
        [BufferError("full"), BufferError("still full")]
    )
    monotonic_values = iter([20.0, 20.01, 20.02])
    monkeypatch.setattr(
        producer_module,
        "monotonic",
        lambda: next(monotonic_values),
    )
    producer = TelemetryProducer(settings)

    producer.publish(event)

    assert len(client.produce_calls) == 3
    assert {(call[1], call[2]) for call in client.produce_calls} == {
        (event.partition_key(), event.serialize())
    }
    assert len(client.delivery_callbacks) == 1
    assert client.poll_calls == [0.1, 0.1, 0]
    assert producer.buffer_full_count == 2
    assert producer.submitted == 1


def test_p09_persistent_saturation_times_out_without_submission(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, client = fake_producer
    client.enqueue_errors.extend(
        [BufferError("full"), BufferError("still full")]
    )
    monotonic_values = iter([100.0, 100.05, 100.11])
    monkeypatch.setattr(
        producer_module,
        "monotonic",
        lambda: next(monotonic_values),
    )
    producer = TelemetryProducer(settings)

    with pytest.raises(TimeoutError, match=event.event_id):
        producer.publish(event, timeout=0.1)

    assert len(client.produce_calls) == 2
    assert client.poll_calls == [pytest.approx(0.05)]
    assert producer.buffer_full_count == 2
    assert producer.enqueue_timeouts == 1
    assert producer.submitted == 0


def test_p10_unexpected_producer_exception_propagates(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    client.enqueue_errors.append(RuntimeError("unexpected producer failure"))
    producer = TelemetryProducer(settings)

    with pytest.raises(RuntimeError, match="unexpected producer failure"):
        producer.publish(event)

    assert producer.submitted == 0
    assert producer.buffer_full_count == 0
    assert client.poll_calls == []


def test_p11_flush_forwards_timeout_and_preserves_zero(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)

    assert producer.flush(timeout=4.5) == 0
    assert client.flush_calls == [4.5]


def test_p12_flush_returns_outstanding_message_count(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
) -> None:
    _, client = fake_producer
    client.flush_result = 2
    producer = TelemetryProducer(settings)

    assert producer.flush(timeout=1.25) == 2
    assert client.flush_calls == [1.25]


def test_p13_zero_flush_result_can_include_failed_delivery(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)
    producer.publish(event)
    client.delivery_results.append(
        (KafkaError(KafkaError._ALL_BROKERS_DOWN), _message())
    )

    assert producer.flush() == 0
    assert producer.failed == 1
    assert producer.delivered == 0
    assert producer.stats()["pending"] == 0


def test_p14_mixed_delivery_statistics_remain_consistent(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
) -> None:
    _, client = fake_producer
    producer = TelemetryProducer(settings)
    events = _make_events(3, session_id="producer-mixed")
    for event in events:
        producer.publish(event)

    client.delivery_results.extend(
        [
            (None, _message()),
            (KafkaError(KafkaError._ALL_BROKERS_DOWN), _message()),
        ]
    )
    client.poll(0)
    client.poll(0)

    stats = producer.stats()
    assert stats == {
        "submitted": 3,
        "delivered": 1,
        "failed": 1,
        "pending": 1,
        "buffer_full_count": 0,
        "enqueue_timeouts": 0,
    }
    assert stats["submitted"] == (
        stats["delivered"] + stats["failed"] + stats["pending"]
    )


def test_p15_same_driver_and_session_keep_stable_partition_key() -> None:
    events = _make_events(5, session_id="partition-test")

    assert len({event.event_id for event in events}) == 5
    assert len({event.partition_key() for event in events}) == 1


def test_p16_delivery_handler_error_propagates_after_delivery_count(
    settings: KafkaSettings,
    fake_producer: tuple[Mock, FakeKafkaProducer],
    event: StreamingEvent,
) -> None:
    """A failed storage acknowledgment leaves the event eligible for duplicate replay."""
    _, client = fake_producer
    handler = Mock(side_effect=sqlite3.OperationalError("database write failed"))
    producer = TelemetryProducer(settings, on_delivered=handler)
    producer.publish(event)
    client.delivery_results.append((None, _message()))

    with pytest.raises(sqlite3.OperationalError, match="database write failed"):
        client.poll(0)

    handler.assert_called_once_with(event.event_id)
    assert producer.delivered == 1
    assert producer.failed == 0
    assert producer.stats()["pending"] == 0
