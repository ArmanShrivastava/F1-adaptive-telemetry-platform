# Previously, we created the simulation engine using DriverConfig, PitStop, and simulate_race(). Now, this script actually uses that engine to run a fictional race between Spartans, Vikings, and Levi, print lap-by-lap telemetry, and display a final summary.



from atp.generator.race_simulator import (
    DriverConfig,
    PitStop,
    simulate_race,
)

drivers = [
    DriverConfig(
        team_id="spartans",
        driver_id="SP-01",
        starting_fuel_kg=10.0,
        starting_tyre="medium",
        pit_stops=(
            PitStop(after_lap=5, next_compound="hard"),
        ),
    ),
    DriverConfig(
        team_id="vikings",
        driver_id="VK-01",
        starting_fuel_kg=3.0,
        starting_tyre="hard",
    ),
    DriverConfig(
        team_id="levi",
        driver_id="LV-01",
        starting_fuel_kg=10.0,
        starting_tyre="soft",
        pit_stops=(
            PitStop(after_lap=7, next_compound="medium"),
        ),
    ),
]


updates = list(
    simulate_race(
        drivers=drivers,
        session_id="race-demo-001",
        num_laps=12,
        seed=42,
    )
)


print("\n========== RACE SIMULATION ==========\n")

for update in updates:
    if update.event_type == "retirement":
        print(
            f"{update.team_id.upper():10} | "
            f"Lap {update.lap_number:2} | "
            f"RETIRED: {update.retirement_reason}"
        )
        continue

    lap = update.telemetry
    assert lap is not None

    pit_status = "PIT STOP" if update.pit_stop else "-"

    print(
        f"{lap.team_id.upper():10} | "
        f"Lap {lap.lap_number:2} | "
        f"Time {lap.lap_time_s:6.2f}s | "
        f"Fuel {lap.fuel_kg:5.2f}kg | "
        f"Tyre {lap.tyre_compound:6} | "
        f"{pit_status}"
    )

print("\n========== RACE SUMMARY ==========\n")

for driver in drivers:
    driver_updates = [
        u for u in updates
        if u.team_id == driver.team_id
        and u.driver_id == driver.driver_id
    ]

    completed_laps = sum(
        u.event_type == "lap_completed"
        for u in driver_updates
    )

    retired = any(
        u.event_type == "retirement"
        for u in driver_updates
    )

    print(
        f"{driver.team_id.upper():10} | "
        f"Completed {completed_laps:2} laps | "
        f"Status: {'RETIRED' if retired else 'FINISHED'}"
    )
