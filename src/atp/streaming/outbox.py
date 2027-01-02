"""Persistent SQLite outbox for race telemetry."""

import sqlite3  # Store events in a small local database.
from pathlib import (  # Work with the database file path.
    Path,  # Represent the path to the database file.
)  # Finish importing path tools.

from atp.streaming.contracts import (
    StreamingEvent,  # Validate events loaded from the database.
)  # Finish importing the event type.


class TelemetryOutbox:  # Keep events safe until they are sent.
    def __init__(self, db_path: Path) -> None:  # Open the local event database.
        db_path.parent.mkdir(  # Make the database folder if needed.
            parents=True,  # Also make any missing parent folders.
            exist_ok=True,  # Do not fail if the folder already exists.
        )  # Finish creating the folder.

        self.connection = sqlite3.connect(db_path)  # Open or create the SQLite database.

        self.connection.execute(  # Allow safe reads while database writes happen.
            "PRAGMA journal_mode=WAL"  # Use SQLite's write-ahead log.
        )  # Finish setting the journal mode.
        self.connection.execute(  # Ask SQLite to save each write reliably.
            "PRAGMA synchronous=FULL"  # Wait for data to reach disk.
        )  # Finish setting the save mode.

        self.connection.execute(  # Create the table for saved events if it is missing.
            """
            -- Keep an event here until it has been sent.
            CREATE TABLE IF NOT EXISTS outbox (
                sequence_id INTEGER PRIMARY KEY AUTOINCREMENT, -- Keep events in insertion order.
                event_id TEXT NOT NULL UNIQUE, -- Prevent saving the same event twice.
                partition_key BLOB NOT NULL, -- Keep the key used to choose a Kafka partition.
                payload BLOB NOT NULL, -- Store the serialized event bytes.
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'sent')), -- Allow only these delivery states.
                created_at TEXT NOT NULL
                    DEFAULT CURRENT_TIMESTAMP, -- Record when the event was saved.
                sent_at TEXT -- Record when Kafka confirmed the event.
            )
            """  # Finish the table creation command.
        )  # Create the table in the database.

        self.connection.execute(  # Add a quick lookup for unsent events.
            """
            -- Find pending events in their original order.
            CREATE INDEX IF NOT EXISTS idx_outbox_pending
            ON outbox (status, sequence_id)
            """  # Finish the index creation command.
        )  # Create the index in the database.

        self.connection.commit()  # Save the table and index changes.

    def save(self, event: StreamingEvent) -> bool:  # Save an event before trying to send it.
        """Persist an event before publishing."""

        with self.connection:  # Save the insert as one database transaction.
            cursor = self.connection.execute(  # Add the event unless it already exists.
                """
                -- Store the event's ID, Kafka key, and serialized data.
                INSERT INTO outbox (
                    event_id,
                    partition_key,
                    payload
                )
                VALUES (?, ?, ?)
                ON CONFLICT(event_id) DO NOTHING
                """,  # Finish the insert command.
                (  # Start the values for the SQL placeholders.
                    event.event_id,  # Use the event ID to identify it.
                    event.partition_key(),  # Save the Kafka partition key.
                    event.serialize(),  # Save the event as JSON bytes.
                ),  # Finish the values for the SQL placeholders.
            )  # Run the insert command.

        return cursor.rowcount == 1  # Say whether a new event was saved.

    def pending(  # Load events that still need to be sent.
        self,  # Use this outbox's database connection.
        limit: int = 100,  # Keep each batch to a manageable size.
    ) -> list[StreamingEvent]:  # Return the events as validated objects.
        """Retrieve unsent events in insertion order."""

        if limit <= 0:  # Reject a batch size that cannot return useful results.
            raise ValueError("Limit must be positive")  # Explain what value is required.

        rows = self.connection.execute(  # Read a batch of events that have not been sent.
            """
            -- Return event data from oldest to newest.
            SELECT payload
            FROM outbox
            WHERE status = 'pending'
            ORDER BY sequence_id
            LIMIT ?
            """,  # Finish the select command.
            (limit,),  # Set the maximum number of events to read.
        ).fetchall()  # Get all rows in this batch.

        return [  # Convert every saved JSON payload back into an event.
            StreamingEvent.model_validate_json(row[0])  # Parse and check one event.
            for row in rows  # Repeat for each row returned by SQLite.
        ]  # Return the list of pending events.

    def mark_sent(self, event_id: str) -> bool:  # Record that Kafka accepted an event.
        """Mark an acknowledged event as sent."""

        with self.connection:  # Save the status update as one database transaction.
            cursor = self.connection.execute(  # Update only an event still marked pending.
                """
                -- Mark the event sent and record the current time.
                UPDATE outbox
                SET status = 'sent',
                    sent_at = CURRENT_TIMESTAMP
                WHERE event_id = ?
                  AND status = 'pending'
                """,  # Finish the update command.
                (event_id,),  # Choose which event to update.
            )  # Run the update command.

        return cursor.rowcount == 1  # Say whether a pending event was updated.

    def is_sent(self, event_id: str) -> bool:
        """Check whether an event has a persisted acknowledgment."""
        row = self.connection.execute(
            "SELECT status FROM outbox WHERE event_id = ?",
            (event_id,),
        ).fetchone()

        return row is not None and row[0] == "sent"

    def stats(self) -> dict[str, int]:  # Count saved, pending, and sent events.
        """Return persistent outbox statistics."""

        rows = self.connection.execute(  # Count rows for each delivery status.
            """
            -- Group saved events by their delivery status.
            SELECT status, COUNT(*)
            FROM outbox
            GROUP BY status
            """  # Finish the count command.
        ).fetchall()  # Get the status and count pairs.

        counts = dict(rows)  # Make status names easy to look up.

        pending = int(counts.get("pending", 0))  # Use zero when no events are pending.
        sent = int(counts.get("sent", 0))  # Use zero when no events have been sent.

        return {  # Return the outbox counts in a simple dictionary.
            "total": pending + sent,  # Count every saved event.
            "pending": pending,  # Count events still waiting to be sent.
            "sent": sent,  # Count events marked as sent.
        }  # Finish the statistics dictionary.

    def close(self) -> None:  # Release the database connection when finished.
        """Close the database connection."""

        self.connection.close()  # Close SQLite so the file is no longer in use.