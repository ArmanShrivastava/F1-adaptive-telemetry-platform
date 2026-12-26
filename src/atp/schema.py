# this file is a dummy file to test the schema generation

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TeamId = Literal["spartans", "vikings", "levi"]
TyreCompound = Literal["soft", "medium", "hard"]


class LapEvent(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        allow_inf_nan=False,
    )

    schema_version: Literal[1] = 1

    event_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    team_id: TeamId
    driver_id: str = Field(min_length=1)

    lap_number: int = Field(ge=1)
    tyre_compound: TyreCompound
    tyre_age_laps: int = Field(ge=0)

    fuel_kg: float = Field(ge=0)
    track_temperature_c: float

    lap_time_s: float | None = Field(
        default=None,
        gt=0,
    )


# this class defines the schema for a lap event in a racing session, including details about the team, driver, lap number, tyre compound, fuel level, track temperature, and lap time. The model configuration ensures that extra fields are forbidden and that infinite or NaN values are not allowed.
