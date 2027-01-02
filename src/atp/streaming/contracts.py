"""Event contracts for race telemetry streaming."""

from datetime import UTC, datetime  # Make and label event times.
from typing import Literal, Self  # Restrict values and describe this model's type.

from pydantic import (
    AwareDatetime,  # Require a date and time with a timezone.
    BaseModel,  # Give the event Pydantic validation.
    ConfigDict,  # Set rules for the event model.
    Field,  # Add checks and defaults to fields.
    model_validator,  # Check values that depend on other fields.
)  # Finish importing Pydantic tools.

from atp.generator.race_simulator import (
    RaceUpdate,  # Use the race update as event data.
)  # Finish importing the race update.


class StreamingEvent(BaseModel):  # Define one checked streaming event.
    model_config = ConfigDict(  # Set rules for every event.
        extra="forbid",  # Reject fields that are not listed below.
        frozen=True,  # Do not allow fields to change after creation.
    )  # Finish setting model rules.

    schema_version: Literal[1] = 1  # Mark this event format as version 1.
    event_id: str = Field(min_length=1)  # Give the event a non-empty ID.
    session_id: str = Field(min_length=1)  # Give the race session a non-empty ID.

    published_at: AwareDatetime = Field(  # Store when this event is published.
        default_factory=lambda: datetime.now(UTC)  # Use the current UTC time.
    )  # Finish the published-time field.

    payload: RaceUpdate  # Store the race update carried by this event.

    @model_validator(mode="after")  # Check the completed event after field checks.
    def validate_identity(self) -> Self:  # Make sure IDs inside the event agree.
        if self.event_id != self.payload.event_id:  # Compare the event IDs.
            raise ValueError("Event IDs must match")  # Report IDs that do not match.

        telemetry = self.payload.telemetry  # Get telemetry data from the race update.

        if telemetry is not None and self.session_id != telemetry.session_id:  # Check IDs when telemetry exists.
            raise ValueError("Session IDs must match")  # Report IDs that do not match.

        return self  # Return the event when all IDs match.

    def partition_key(self) -> bytes:  # Make a key for grouping related events.
        key = (  # Join the session, team, and driver IDs.
            f"{self.session_id}:"  # Add the session ID and a separator.
            f"{self.payload.team_id}:"  # Add the team ID and a separator.
            f"{self.payload.driver_id}"  # Add the driver ID.
        )  # Finish building the key.

        return key.encode("utf-8")  # Turn the key into bytes for streaming.

    def serialize(self) -> bytes:  # Convert the event to bytes for sending.
        return self.model_dump_json().encode("utf-8")  # Make JSON text, then encode it.