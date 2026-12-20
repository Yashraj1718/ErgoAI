from typing import Annotated, Literal

from pydantic import Field, field_validator

from app.schemas.common import ResponseModel, StrictModel, UTCDateTime


class TipOut(ResponseModel):
    content: str
    generated_at: UTCDateTime | None
    setup_id: int | None
    source: Literal["gemini", "fallback", "no_data"]
    cached: bool


class TipRefresh(StrictModel):
    setup_id: Annotated[int, Field(ge=1)] | None = None


class ConversationOut(ResponseModel):
    id: int
    title: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class MessageOut(ResponseModel):
    id: int
    role: Literal["user", "model"]
    content: str
    created_at: UTCDateTime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class MessageCreate(StrictModel):
    content: Annotated[str, Field(min_length=1, max_length=1000)]

    @field_validator("content")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Type a question first.")
        return value
