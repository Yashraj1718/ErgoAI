"""Shared building blocks for request and response models."""

from datetime import datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from pydantic import AfterValidator, BaseModel, ConfigDict


class StrictModel(BaseModel):
    """Request bodies: unknown fields are an error, not silently ignored."""

    model_config = ConfigDict(extra="forbid")


class ResponseModel(BaseModel):
    """Response bodies: built from DB rows (dicts) or objects."""

    model_config = ConfigDict(from_attributes=True)


def _as_utc(value: datetime) -> datetime:
    # MySQL returns naive datetimes; ours are always UTC. Attaching the zone
    # makes the JSON carry "Z" so browsers don't read it as local time.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]


def _clean_text(value: str) -> str:
    return " ".join(value.split())  # trim and collapse internal whitespace


CleanText = Annotated[str, AfterValidator(_clean_text)]


def _valid_timezone(value: str) -> str:
    value = value.strip()
    if value not in _known_timezones():
        raise ValueError("Choose a time zone from the list, for example Asia/Kolkata.")
    try:
        ZoneInfo(value)
    except ZoneInfoNotFoundError as e:
        raise ValueError("Unknown time zone.") from e
    return value


_TZ_CACHE: set[str] = set()


def _known_timezones() -> set[str]:
    if not _TZ_CACHE:
        _TZ_CACHE.update(available_timezones())
        _TZ_CACHE.add("UTC")
    return _TZ_CACHE


TimeZoneName = Annotated[str, AfterValidator(_valid_timezone)]
