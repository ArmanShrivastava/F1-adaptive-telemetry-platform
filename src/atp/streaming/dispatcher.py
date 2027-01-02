"""Dispatch persistent telemetry events to Kafka."""

from atp.streaming.config import (
    KafkaSettings,  # Hold Kafka broker and topic settings.
)  # Finish importing settings.
from atp.streaming.outbox import (
    TelemetryOutbox,  # Load and update saved events.
)  # Finish importing the outbox.
from atp.streaming.producer import (
    TelemetryProducer,  # Send events and report delivery results.
)  # Finish importing the producer.


class OutboxDispatcher:  # Move saved events from the outbox to Kafka.
    def __init__(  # Connect the saved-event store to Kafka.
        self,  # Keep state on this dispatcher.
        outbox: TelemetryOutbox,  # Provide the store of pending events.
        settings: KafkaSettings,  # Provide Kafka connection settings.
    ) -> None:  # This method sets up the dispatcher.
        self.outbox = outbox  # Keep the outbox for loading and updating events.

        self.producer = TelemetryProducer(  # Create a producer for sending events.
            settings,  # Tell it how to connect to Kafka.
            on_delivered=self.acknowledge,  # Mark events sent after Kafka confirms them.
        )  # Finish creating the producer.

    def acknowledge(self, event_id: str) -> None:  # Handle a confirmed event delivery.
        """Mark successfully delivered events as sent."""

        self.outbox.mark_sent(event_id)  # Update the saved event's status.

    def dispatch(  # Send a batch of saved events.
        self,  # Use this dispatcher's outbox and producer.
        limit: int = 100,  # Limit how many events to send at once.
    ) -> dict[str, int]:  # Return counts for this dispatch run.
        """Replay pending events in insertion order."""

        if self.producer.stats()["pending"] != 0:  # Avoid mixing with an earlier unfinished batch.
            raise RuntimeError(  # Tell the caller dispatch cannot safely continue.
                "Previous deliveries are still pending"  # Explain what must finish first.
            )  # Finish raising the error.

        events = self.outbox.pending(limit)  # Load the oldest unsent events.

        attempted = 0  # Count events this run tries to queue.
        acknowledged = 0  # Count events Kafka confirms as sent.

        for event in events:  # Process each saved event in order.
            attempted += 1  # Count this event before trying to queue it.

            before = self.producer.delivered  # Remember deliveries before this event.

            try:  # Try to put this event into Kafka's send queue.
                self.producer.publish(event)  # Queue this saved event for sending.

            except TimeoutError:  # Stop if Kafka's queue stayed full too long.
                break  # Try this and later events during a future dispatch.

            remaining = self.producer.flush()  # Wait for this event's delivery result.

            if remaining != 0:  # Check whether Kafka still has messages to send.
                break  # Stop before starting another event.

            if self.producer.delivered == before:  # Check whether this event was confirmed.
                break  # Stop if Kafka did not report a successful delivery.

            if not self.outbox.is_sent(event.event_id):
                break

            acknowledged += 1  # Count the event confirmed by Kafka.

        return {  # Report what happened during this dispatch.
            "attempted": attempted,  # Events the dispatcher tried to send.
            "acknowledged": acknowledged,  # Events Kafka confirmed as sent.
            "pending": self.outbox.stats()["pending"],  # Events still saved for later.
        }  # Finish the dispatch result.