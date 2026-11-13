
from atp.generator.telemetry import generate_laps


def test_baseline_generates_valid_laps():
    events = list(
        generate_laps(
            team_id="spartans",
            session_id="baseline-001",
            num_laps=5,
            seed=42,
        )
    )

    assert len(events) == 5
    assert [event.lap_number for event in events] == [
        1, 2, 3, 4, 5
    ]
    assert all(event.team_id == "spartans" for event in events)
    assert all(event.lap_time_s is not None for event in events)


def test_baseline_is_reproducible():
    first = list(
        generate_laps(
            "vikings",
            "baseline-002",
            num_laps=5,
            seed=42,
        )
    )

    second = list(
        generate_laps(
            "vikings",
            "baseline-002",
            num_laps=5,
            seed=42,
        )
    )

    assert first == second
