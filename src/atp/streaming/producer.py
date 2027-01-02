"""Reusable Kafka producer for race telemetry."""

from collections.abc import (  # Use a type for the delivery notification.
    Callable,  # Describe a function that can be called later.
)  # Finish importing callback types.
from time import (  # Measure how long queue retries take.
    monotonic,  # Read a clock that does not move backward.
)  # Finish importing time tools.

from confluent_kafka import (  # Use Kafka's producer and delivery types.
    KafkaError,  # Describe a Kafka delivery error.
    Message,  # Describe the sent Kafka message.
    Producer,  # Send events to Kafka.
)  # Finish importing Kafka tools.

from atp.streaming.config import (
    KafkaSettings,  # Hold broker and topic settings.
)  # Finish importing settings.
from atp.streaming.contracts import (
    StreamingEvent,  # Hold one validated race event.
)  # Finish importing the event type.


class TelemetryProducer:  # Send race telemetry events to Kafka.
    def __init__(  # Set up the Kafka producer and delivery counters.
        self,  # Store state on this producer object.
        settings: KafkaSettings,  # Provide broker and topic settings.
        on_delivered: Callable[[str], None] | None = None,  # Optionally notify when an event is sent.
    ) -> None:  # This method only sets up the producer.
        self.settings = settings  # Keep settings for publishing events.
        self.producer = Producer(settings.producer_config())  # Create the Kafka client.

        self.on_delivered = on_delivered  # Keep the optional delivery notification.

        self.submitted = 0  # Count events accepted into Kafka's send queue.
        self.delivered = 0  # Count events Kafka confirms as sent.
        self.failed = 0  # Count events Kafka reports as failed.

        self.buffer_full_count = 0  # Count times Kafka's local queue was full.
        self.enqueue_timeouts = 0  # Count events that could not queue in time.

    def delivery_report(  # Handle the result after Kafka tries to send an event.
        self,  # Update this producer's counters.
        error: KafkaError | None,  # Hold an error, or None if sending worked.
        message: Message,  # Hold the topic, partition, and offset.
        event_id: str,  # Identify which event Kafka tried to send.
    ) -> None:  # This callback does not return a value.
        """Handle successful and failed message deliveries."""

        if error is not None:  # Check whether Kafka reported a send failure.
            self.failed += 1  # Record one failed event.

            print(  # Show which event failed and why.
                f"Delivery failed: "  # Start the failure message.
                f"event={event_id}, error={error}"  # Add the event ID and error.
            )  # Finish printing the failure.

        else:  # Run when Kafka confirms the event was sent.
            self.delivered += 1  # Record one delivered event.

            if self.on_delivered is not None:  # Check whether a notification was provided.
                self.on_delivered(event_id)  # Tell the caller this event was delivered.

            print(  # Show where Kafka stored the event.
                f"Delivered: event={event_id}, "  # Print the event ID.
                f"topic={message.topic()}, "  # Print the destination topic.
                f"partition={message.partition()}, "  # Print the topic partition.
                f"offset={message.offset()}"  # Print the event's position.
            )  # Finish printing the delivery details.

    def publish(  # Add one event to Kafka's outgoing queue.
        self,  # Use this producer's settings and queue.
        event: StreamingEvent,  # Hold the event to publish.
        timeout: float = 10.0,  # Limit how long to wait when the queue is full.
    ) -> None:  # Raise an error if the event cannot be queued in time.
        """Queue an event with bounded backpressure handling."""

        key = event.partition_key()  # Keep related events in the same Kafka partition.
        value = event.serialize()  # Convert the event to bytes for Kafka.

        deadline = monotonic() + timeout  # Set when the queue wait must stop.

        def callback(  # Connect Kafka's result to this event's ID.
            error: KafkaError | None,  # Receive any send error from Kafka.
            message: Message,  # Receive the Kafka message details.
        ) -> None:  # Pass the result to the delivery handler.
            self.delivery_report(  # Update counters and notify the caller.
                error,  # Pass along the send result.
                message,  # Pass along the message details.
                event.event_id,  # Identify this event in the result.
            )  # Finish handling this delivery result.

        while True:  # Retry until queued or the timeout is reached.
            try:  # Try to add the event to Kafka's local queue.
                self.producer.produce(  # Put the event into the outgoing queue.
                    topic=self.settings.topic,  # Choose the configured topic.
                    key=key,  # Choose a partition using the event key.
                    value=value,  # Send the serialized event.
                    callback=callback,  # Get Kafka's delivery result later.
                )  # Finish adding the event to the queue.

            except BufferError:  # Kafka's local send queue has no room.
                self.buffer_full_count += 1  # Record this full-queue attempt.

                remaining = deadline - monotonic()  # Find how much wait time remains.

                if remaining <= 0:  # Stop waiting when the time limit is reached.
                    self.enqueue_timeouts += 1  # Record the event that timed out.

                    raise TimeoutError(  # Tell the caller the event could not be queued.
                        f"Producer buffer full: "  # Explain what went wrong.
                        f"{event.event_id}"  # Include the event ID for troubleshooting.
                    ) from None  # Hide the lower-level queue error.

                self.producer.poll(  # Process callbacks and wait briefly for queue space.
                    min(0.1, remaining)  # Never wait longer than 0.1 seconds or the timeout.
                )  # Finish processing Kafka events.

            else:  # Run only after Kafka accepts the event into its queue.
                self.submitted += 1  # Count the event accepted for sending.
                self.producer.poll(0)  # Process ready callbacks without waiting.
                return  # Finish; Kafka will send the event in the background.

    def flush(self, timeout: float = 35.0) -> int:  # Wait for queued events to finish sending.
        """Wait for outstanding message deliveries."""

        return self.producer.flush(timeout)  # Return how many messages remain after timeout.

    def stats(self) -> dict[str, int]:  # Get counts for event delivery and queue pressure.
        """Return producer delivery statistics."""

        return {  # Give the caller all counts in one dictionary.
            "submitted": self.submitted,  # Events accepted into Kafka's send queue.
            "delivered": self.delivered,  # Events Kafka confirmed as sent.
            "failed": self.failed,  # Events Kafka reported as failed.
            "pending": (  # Events without a final delivery result yet.
                self.submitted  # Start with all accepted events.
                - self.delivered  # Exclude events that were sent.
                - self.failed  # Exclude events that failed.
            ),  # Finish counting events still pending.
            "buffer_full_count": self.buffer_full_count,  # Times the local queue was full.
            "enqueue_timeouts": self.enqueue_timeouts,  # Events that timed out before queueing.
        }  # Finish the statistics dictionary.