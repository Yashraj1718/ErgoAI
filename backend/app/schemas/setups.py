from typing import Annotated

from pydantic import Field

from app.schemas.common import CleanText, ResponseModel, StrictModel, UTCDateTime

SetupName = Annotated[CleanText, Field(min_length=1, max_length=80)]
Description = Annotated[CleanText, Field(max_length=500)]
Angle = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]


class SetupCreate(StrictModel):
    name: SetupName
    description: Description | None = None


class SetupUpdate(StrictModel):
    name: SetupName | None = None
    description: Description | None = None


class CalibrationSummary(ResponseModel):
    id: int
    version: int
    created_at: UTCDateTime


class SetupOut(ResponseModel):
    id: int
    name: str
    description: str | None
    archived: bool
    created_at: UTCDateTime
    current_calibration: CalibrationSummary | None
    last_monitored_at: UTCDateTime | None


class CalibrationCreate(StrictModel):
    """The averaged baseline computed in the browser by CalibrationCollector."""

    shoulder_tilt: Angle
    head_tilt: Angle
    neck_inclination: Angle
    sample_count: Annotated[int, Field(ge=10, le=10_000)]


class CalibrationOut(ResponseModel):
    id: int
    setup_id: int
    version: int
    shoulder_tilt: float
    head_tilt: float
    neck_inclination: float
    sample_count: int
    restored_from_version: int | None
    created_at: UTCDateTime
    is_current: bool
