"""Unit tests for streaming event contracts."""

import pytest  # Provide fixtures and checks for expected errors.
from pydantic import (  # Check that invalid events fail validation.
    ValidationError,  # Represent a Pydantic validation failure.
)  # Finish importing validation tools.

from atp.generator.race_simulator import (
    DriverConfig,  # Set up a simulated driver.
    simulate_race,  # Generate race updates for the tests.
)  # Finish importing race simulation tools.
from atp.streaming.contracts import (
    StreamingEvent,  # Build and check streaming event objects.
)  # Finish importing the event contract.


@pytest.fixture  # Let tests reuse one valid event.
def event() -> StreamingEvent:  # Build a valid event for test cases.
    update = next(  # Get the first race update from the simulation.
        simulate_race(  # Generate a short sample race.
            drivers=[  # Use one driver to keep the test data small.
                DriverConfig(  # Set up that driver's race details.
                    team_id="spartans",  # Choose a valid team.
                    driver_id="SP-01",  # Give the driver a stable ID.
                )  # Finish the driver settings.
            ],  # Finish the driver list.
            session_id="race-test-001",  # Give the sample race a session ID.
            num_laps=1,  # Generate only one lap.
        )  # Finish generating race updates.
    )  # Keep the first update.

    return StreamingEvent(  # Wrap the update in a streaming event.
        event_id=update.event_id,  # Copy the update's event ID.
        session_id="race-test-001",  # Match the simulated session ID.
        payload=update,  # Store the generated race update.
    )  # Return a valid sample event.


def test_serialization_round_trip(  # Check converting an event to and from JSON.
    event: StreamingEvent,  # Use the shared valid event.
) -> None:  # This test checks behavior with assertions.
    restored = StreamingEvent.model_validate_json(  # Read JSON back into an event.
        event.serialize()  # Convert the original event to JSON bytes.
    )  # Store the restored event.

    assert restored == event  # The restored event should match the original.


def test_partition_key(  # Check the key used to group related Kafka messages.
    event: StreamingEvent,  # Use the shared valid event.
) -> None:  # This test checks behavior with an assertion.
    assert event.partition_key() == (  # Compare the generated partition key.
        b"race-test-001:spartans:SP-01"  # Expect session, team, and driver IDs.
    )  # Finish checking the key.


def test_event_id_mismatch_rejected(  # Check that mismatched event IDs are rejected.
    event: StreamingEvent,  # Use the shared valid event as the starting point.
) -> None:  # This test expects validation to fail.
    with pytest.raises(ValidationError):  # Require Pydantic to report invalid data.
        StreamingEvent(  # Try to build an event with conflicting IDs.
            event_id="incorrect-id",  # Use an ID different from the payload's ID.
            session_id=event.session_id,  # Keep the session ID valid.
            payload=event.payload,  # Reuse the original race update.
        )  # Building this event should raise an error.


def test_session_id_mismatch_rejected(  # Check that mismatched session IDs are rejected.
    event: StreamingEvent,  # Use the shared valid event as the starting point.
) -> None:  # This test expects validation to fail.
    with pytest.raises(ValidationError):  # Require Pydantic to report invalid data.
        StreamingEvent(  # Try to build an event with conflicting session IDs.
            event_id=event.event_id,  # Keep the event ID valid.
            session_id="incorrect-session",  # Use a different session ID.
            payload=event.payload,  # Reuse the original race update.
        )  # Building this event should raise an error.


def test_unsupported_schema_version_rejected(  # Check that unknown schema versions fail.
    event: StreamingEvent,  # Use the shared valid event as the starting point.
) -> None:  # This test expects validation to fail.
    data = event.model_dump()  # Copy the event fields into a dictionary.
    data["schema_version"] = 2  # Change the version to an unsupported value.

    with pytest.raises(ValidationError):  # Require Pydantic to report invalid data.
        StreamingEvent.model_validate(data)  # Try to build an event with version 2.


def test_extra_field_rejected(  # Check that unknown fields are not accepted.
    event: StreamingEvent,  # Use the shared valid event as the starting point.
) -> None:  # This test expects validation to fail.
    data = event.model_dump()  # Copy the event fields into a dictionary.
    data["unexpected_field"] = True  # Add a field the contract does not define.

    with pytest.raises(ValidationError):  # Require Pydantic to report invalid data.
        StreamingEvent.model_validate(data)  # Try to build an event with the extra field.


def test_partition_key_stable_across_laps() -> None:  # Keep one driver's events together.
    updates = simulate_race(  # Generate race updates to compare their keys.
        drivers=[  # Use the same single driver on every lap.
            DriverConfig(  # Set up the driver's race details.
                team_id="spartans",  # Choose a valid team.
                driver_id="SP-01",  # Keep the driver ID constant.
            )  # Finish the driver settings.
        ],  # Finish the driver list.
        session_id="race-test-002",  # Give this test a separate session ID.
        num_laps=5,  # Generate five updates to compare.
    )  # Finish generating race updates.

    events = [  # Wrap each race update as a streaming event.
        StreamingEvent(  # Build one event from each update.
            event_id=update.event_id,  # Copy that update's unique ID.
            session_id="race-test-002",  # Use the same session for all events.
            payload=update,  # Store the update as the event payload.
        )  # Finish building one event.
        for update in updates  # Repeat for every generated update.
    ]  # Finish making the event list.

    assert len(events) == 5  # Confirm the simulator made five events.
    assert len({e.partition_key() for e in events}) == 1  # Confirm all events share one key.
    assert len({e.event_id for e in events}) == 5  # Confirm every event has a unique ID.