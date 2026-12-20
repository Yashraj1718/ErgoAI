from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, Field, model_validator

from app.posture import DEVIATION_FIELDS, THRESHOLDS
from app.schemas.common import ResponseModel, StrictModel, UTCDateTime

Angle = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]
Seconds = Annotated[int, Field(ge=0, le=7 * 86400)]


class SessionStart(StrictModel):
    setup_id: Annotated[int, Field(ge=1)]


class Baseline(ResponseModel):
    id: int
    version: int
    shoulder_tilt: float
    head_tilt: float
    neck_inclination: float


class SessionStarted(ResponseModel):
    session_id: int
    setup_id: int
    setup_name: str
    started_at: UTCDateTime
    calibration: Baseline
    heartbeat_interval_seconds: int
    timeout_seconds: int


class Heartbeat(StrictModel):
    active_seconds: Seconds


class SessionEnd(StrictModel):
    active_seconds: Seconds | None = None


class SessionOut(ResponseModel):
    id: int
    setup_id: int
    setup_name: str
    calibration_version: int
    started_at: UTCDateTime
    ended_at: UTCDateTime | None
    active_seconds: int
    end_reason: str | None
    alert_count: int


class EventCreate(StrictModel):
    """
    One alert: the deviation of each violated measurement at the moment the
    alert fired, and 0 for the others (the convention from the original app).
    The setup, calibration and time are NOT accepted from the client: the
    server takes them from the session and its own clock.
    """

    shoulder_deviation: Angle = 0.0
    head_deviation: Angle = 0.0
    neck_deviation: Angle = 0.0

    @model_validator(mode="after")
    def must_be_a_real_violation(self):
        values = {name: getattr(self, name) for name in DEVIATION_FIELDS}
        if all(v == 0 for v in values.values()):
            raise ValueError("At least one deviation must be non-zero.")
        for name, value in values.items():
            threshold = THRESHOLDS[DEVIATION_FIELDS[name]]
            if value != 0 and abs(value) <= threshold:
                raise ValueError(f"{name} must be 0 or beyond ±{threshold}°.")
        return self


class EventOut(ResponseModel):
    id: int
    session_id: int
    setup_id: int
    setup_name: str
    calibration_version: int
    shoulder_deviation: float
    head_deviation: float
    neck_deviation: float
    occurred_at: UTCDateTime


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: int | None = None
