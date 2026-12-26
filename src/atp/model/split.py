"""split our complelte race session into training and testing data"""

from collections.abc import Iterable


def split_sessions(
    session_ids: Iterable[str],
    train_fraction: float = 0.8,
) -> tuple[set[str], set[str]]:

    # Code	Meaning
    # def split_sessions	Define a function called split_sessions
    # session_ids	The session IDs we want to divide
    # Iterable[str]	Any collection we can loop through that produces strings
    # train_fraction: float	A decimal number representing the training proportion
    # = 0.8	Default to 80% training data
    # tuple[set[str], set[str]]	Return two sets of strings: training IDs and testing IDs

    # A set is a collection of unique elements.
    # What is Iterable[str]?
    # It means we can pass a list, tuple, set, or generator that produces strings.

    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must be between 0 and 1")

    sessions = sorted(set(session_ids))

    if len(sessions) < 2:
        raise ValueError("At least two sessions are required")

    split_index = int(len(sessions) * train_fraction)

    if not 0 < split_index < len(sessions):
        raise ValueError("The split must contain both train and test sessions")

    train_sessions = set(sessions[:split_index])
    test_sessions = set(sessions[split_index:])

    return train_sessions, test_sessions


# In our project, we have:
# 1. src/atp/model/split.py — Contains the split_sessions() function.
# 2. scripts/split_dataset.py — Uses that function to split the actual CSV dataset.

# """	model/split.py	scripts/split_dataset.py
# Main responsibility	Decide which session IDs go into each group	Create the actual training and testing datasets
# Input	Session IDs	Full CSV containing telemetry
# Output	Two sets of session IDs	Two CSV files
# Uses Pandas?	Not required	Yes
# Reads files?	No	Yes
# Saves files?	No	Yes
# Can be reused elsewhere?	Yes	Primarily a workflow script"""
