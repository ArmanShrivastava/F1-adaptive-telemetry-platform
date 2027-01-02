"""Unit tests for Kafka streaming configuration."""

import pytest  # Set environment variables safely during a test.

from atp.streaming.config import (
    KafkaSettings,  # Load and validate Kafka configuration.
)  # Finish importing settings.


def test_default_configuration() -> None:  # Check the standard Kafka settings.
    settings = KafkaSettings()  # Load settings without custom environment values.

    assert settings.topic == "f1.race-events.v1"  # Use the default event topic.
    assert settings.acks == "all"  # Require broker confirmations.
    assert settings.enable_idempotence is True  # Allow safe producer retries.
    assert settings.linger_ms == 5  # Wait briefly to group messages.
    assert settings.delivery_timeout_ms == 30000  # Stop delivery attempts after 30 seconds.
    assert settings.compression_type == "lz4"  # Compress messages before sending.


def test_default_bootstrap_servers() -> None:  # Check the local broker addresses.
    settings = KafkaSettings()  # Load the default broker list.

    assert settings.bootstrap_servers.split(",") == [  # Compare the broker addresses.
        "127.0.0.1:29092",  # Address for broker 0.
        "127.0.0.1:39092",  # Address for broker 1.
        "127.0.0.1:49092",  # Address for broker 2.
    ]  # Finish checking the local broker list.


def test_environment_override(  # Check that environment variables can change settings.
    monkeypatch: pytest.MonkeyPatch,  # Provide safe temporary environment changes.
) -> None:  # This test checks the loaded values.
    monkeypatch.setenv(  # Override the broker address for this test.
        "KAFKA_BOOTSTRAP_SERVERS",  # Use the setting's environment variable name.
        "redpanda.streaming.svc.cluster.local:9092",  # Point to the cluster broker.
    )  # Finish setting the broker address.
    monkeypatch.setenv(  # Override the client name for this test.
        "KAFKA_CLIENT_ID",  # Use the setting's environment variable name.
        "f1-k8s-producer",  # Give the producer a cluster-specific name.
    )  # Finish setting the client name.
    monkeypatch.setenv(  # Override the Kafka topic for this test.
        "KAFKA_TOPIC",  # Use the setting's environment variable name.
        "f1.production.v1",  # Choose the production event topic.
    )  # Finish setting the topic.

    settings = KafkaSettings()  # Load settings using the temporary overrides.

    assert settings.bootstrap_servers == (  # Check the overridden broker address.
        "redpanda.streaming.svc.cluster.local:9092"  # Expect the cluster broker.
    )  # Finish checking the broker address.
    assert settings.client_id == "f1-k8s-producer"  # Check the overridden client name.
    assert settings.topic == "f1.production.v1"  # Check the overridden topic.


def test_numeric_environment_override(  # Check that numeric values are parsed from text.
    monkeypatch: pytest.MonkeyPatch,  # Provide safe temporary environment changes.
) -> None:  # This test checks the loaded numbers.
    monkeypatch.setenv("KAFKA_LINGER_MS", "20")  # Set the message grouping delay.
    monkeypatch.setenv(  # Set the maximum delivery time.
        "KAFKA_DELIVERY_TIMEOUT_MS",  # Use the setting's environment variable name.
        "60000",  # Provide 60 seconds as text for Pydantic to parse.
    )  # Finish setting the delivery timeout.

    settings = KafkaSettings()  # Load and parse the temporary values.

    assert settings.linger_ms == 20  # Confirm the delay was parsed as an integer.
    assert settings.delivery_timeout_ms == 60000  # Confirm the timeout was parsed.


def test_producer_config_mapping() -> None:  # Check names expected by the Kafka client.
    settings = KafkaSettings()  # Load the default producer settings.
    config = settings.producer_config()  # Convert them to Kafka option names.

    assert config == {  # Compare every option passed to the Kafka producer.
        "bootstrap.servers": settings.bootstrap_servers,  # Set the broker addresses.
        "client.id": settings.client_id,  # Set the producer name.
        "acks": settings.acks,  # Set the required broker confirmations.
        "enable.idempotence": settings.enable_idempotence,  # Enable safe retries.
        "linger.ms": settings.linger_ms,  # Set message grouping delay.
        "delivery.timeout.ms": settings.delivery_timeout_ms,  # Set maximum send time.
        "compression.type": settings.compression_type,  # Set message compression.
    }  # Finish checking the Kafka configuration.
    