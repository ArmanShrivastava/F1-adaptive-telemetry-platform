"""Configuration for Kafka telemetry streaming."""

from pydantic_settings import (  # Read settings from code and environment.
    BaseSettings,  # Load settings from code and environment variables.
    SettingsConfigDict,  # Set rules for loading settings.
)  # Finish importing Pydantic settings tools.


class KafkaSettings(BaseSettings):  # Hold the settings used by the Kafka producer.
    model_config = SettingsConfigDict(  # Tell Pydantic how to load these settings.
        env_prefix="KAFKA_",  # Allow environment variables like KAFKA_TOPIC to override values.
        extra="ignore",  # Ignore unrelated environment variables.
    )  # Finish the settings rules.

    bootstrap_servers: str = (  # List the local Kafka addresses the producer can connect to.
        "127.0.0.1:29092,"  # Connect to the first Redpanda broker.
        "127.0.0.1:39092,"  # Connect to the second Redpanda broker.
        "127.0.0.1:49092"  # Connect to the third Redpanda broker.
    )  # Finish the broker address list.

    topic: str = "f1.race-events.v1"  # Choose where race events are published.
    client_id: str = "f1-telemetry-producer"  # Give this producer a recognizable name.

    acks: str = "all"  # Wait for all in-sync brokers to confirm each message.
    enable_idempotence: bool = True  # Prevent retries from creating duplicate messages.

    linger_ms: int = 5  # Wait briefly to group messages and send them together.
    delivery_timeout_ms: int = 30000  # Stop trying to deliver a message after 30 seconds.

    compression_type: str = "lz4"  # Compress messages to reduce network traffic.

    def producer_config(self) -> dict[str, str | int | bool]:  # Build settings for the Kafka library.
        return {  # Map Python setting names to Kafka's required option names.
            "bootstrap.servers": self.bootstrap_servers,  # Tell Kafka where the brokers are.
            "client.id": self.client_id,  # Set the producer name shown to the brokers.
            "acks": self.acks,  # Set how many broker confirmations to require.
            "enable.idempotence": self.enable_idempotence,  # Make safe retries possible.
            "linger.ms": self.linger_ms,  # Set how long to group messages before sending.
            "delivery.timeout.ms": self.delivery_timeout_ms,  # Set the maximum delivery time.
            "compression.type": self.compression_type,  # Set how messages are compressed.
        }  # Return all Kafka producer options.