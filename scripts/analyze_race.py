# cript uses Pandas to analyze the data and Matplotlib to create a graph.

# Reads the generated telemetry CSV.



# Converts pit-stop values into booleans.



# Calculates racing statistics for each team.



# Plots lap times for all three teams.



# Saves the graph as a PNG image.


"""Analyze and visualize synthetic race telemetry."""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def main() -> None:
    data_dir = Path("data/generated/race-demo-001")

    # Read the CSV into a pandas DataFrame.
    df = pd.read_csv(data_dir / "laps.csv")

    # Make the pit-stop column explicitly boolean.
    df["pit_stop"] = (
        df["pit_stop"]
        .astype(str)
        .str.lower()
        .eq("true")
    )

    print("\n=== DATASET INFORMATION ===")
    print(f"Total completed laps: {len(df)}")
    print(f"Teams: {df['team_id'].unique().tolist()}")

    # Analyze normal racing laps separately from pit laps.
    normal_laps = df.loc[~df["pit_stop"]]

    summary = (
        normal_laps.groupby("team_id")["lap_time_s"]
        .agg(["count", "mean", "min"])
        .round(2)
    )

    print("\n=== LAP TIME SUMMARY ===")
    print(summary.to_string())

    # Create a single graph for all teams.
    fig, ax = plt.subplots(figsize=(11, 6))

    for team, laps in df.groupby("team_id"):
        laps = laps.sort_values("lap_number")

        ax.plot(
            laps["lap_number"],
            laps["lap_time_s"],
            marker="o",
            label=team.title(),
        )

        # Mark the laps that include pit stops.
        pit_laps = laps.loc[laps["pit_stop"]]

        ax.scatter(
            pit_laps["lap_number"],
            pit_laps["lap_time_s"],
            marker="x",
            s=100,
        )

    ax.set_title("Synthetic Motorsport Race — Lap Times")
    ax.set_xlabel("Lap Number")
    ax.set_ylabel("Lap Time (seconds)")
    ax.legend()
    ax.grid(True, alpha=0.3)

    fig.tight_layout()

    chart_path = data_dir / "lap_times.png"
    fig.savefig(chart_path, dpi=150)
    plt.close(fig)

    print(f"\nChart saved to: {chart_path}")


if __name__ == "__main__":
    main()
