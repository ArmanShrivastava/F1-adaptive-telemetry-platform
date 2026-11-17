
# This module checks whether the generated racing CSV is valid and usable.
"""Check the quality of our synthetic racing dataset."""

# Import Path so we can build file paths reliably from the project directory.
from pathlib import Path

# Import pandas to load and analyze the CSV dataset.
import pandas as pd

# Define the location of the generated lap data file.
data_path = Path("data/generated/race-demo-001/laps.csv")

# Read the CSV into a DataFrame for validation checks.
df = pd.read_csv(data_path)

# Print the total number of laps in the dataset.
print("Total laps:", len(df))
# Print how many unique teams are represented in the data.
print("Teams:", df["team_id"].nunique())
# Print how many duplicate event IDs exist, which would indicate repeated rows.
print("Duplicate event IDs:", df["event_id"].duplicated().sum())
# Print the total number of missing values across all columns.
print("Missing values:", df.isnull().sum().sum())

# Convert the pit_stop column to a boolean-like series by turning values into strings,
# lowercasing them, and checking whether they equal "true".
pit_stops = (
    df["pit_stop"]
    .astype(str)
    .str.lower()
    .eq("true")
)

# Print how many laps recorded an actual pit stop.
print("Pit stops:", pit_stops.sum())

# Print a heading before listing the number of laps recorded for each team.
print("\nLaps completed by each team:")
# Group rows by team and count how many laps each team has.
print(df.groupby("team_id").size())

# Ensure every event_id appears only once in the dataset.
assert df["event_id"].is_unique
# Ensure all lap_time_s values are present and not missing.
assert df["lap_time_s"].notna().all()
# Ensure every lap time is strictly positive to rule out bad or zero-duration laps.
assert (df["lap_time_s"] > 0).all()

# Print a success message once all validation checks pass.
print("\nDataset validation passed!")
