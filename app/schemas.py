"""Pydantic schemas for strict webhook payload validation and API responses."""

from datetime import datetime, timezone
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# Allow letters, digits, dots, underscores, and hyphens (no spaces or special symbols)
IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")


class WebhookEventIn(BaseModel):
    """Strict input schema for incoming webhook events."""

    # Reject unknown top-level fields so typos or unexpected keys are caught early
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(
        ...,
        min_length=3,
        max_length=128,
        description="Unique event identifier used for idempotency checks.",
    )
    source: str = Field(
        ...,
        min_length=2,
        max_length=64,
        description="System that emitted the webhook (e.g. 'stripe', 'github').",
    )
    event_type: str = Field(
        ...,
        min_length=3,
        max_length=100,
        description="Event category/name (e.g. 'payment.succeeded').",
    )
    timestamp: datetime = Field(
        ...,
        description="ISO-8601 timestamp when the event occurred.",
    )
    payload: dict[str, Any] = Field(
        ...,
        description="Flexible JSON object containing event-specific fields.",
    )

    @field_validator("event_id", "source", "event_type")
    @classmethod
    def validate_identifier(cls, value: str) -> str:
        """Trim surrounding spaces and ensure identifiers contain no internal whitespace."""
        cleaned = value.strip()
        if not IDENTIFIER_PATTERN.match(cleaned):
            raise ValueError(
                "Must contain only letters, numbers, dots (.), underscores (_), or hyphens (-)."
            )
        return cleaned

    @field_validator("timestamp", mode="before")
    @classmethod
    def require_iso_datetime_string(cls, value: Any) -> Any:
        """Reject numeric or boolean values so only ISO-8601 strings (or datetimes) pass."""
        if isinstance(value, (bool, int, float)):
            raise ValueError("Timestamp must be an ISO-8601 datetime string, not a number.")
        return value

    @field_validator("timestamp")
    @classmethod
    def normalize_utc_timestamp(cls, value: datetime) -> datetime:
        """Attach UTC timezone if the incoming timestamp is naive."""
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @field_validator("payload")
    @classmethod
    def validate_non_empty_payload(cls, value: dict[str, Any]) -> dict[str, Any]:
        """Ensure the payload dictionary contains at least one key."""
        if not value:
            raise ValueError("Payload dictionary must not be empty.")
        return value


def format_validation_error(exc: ValidationError) -> str:
    """Convert Pydantic's structured errors into a clear single-line reason string."""
    parts: list[str] = []
    for err in exc.errors():
        # Join nested field locations like ("payload",) -> "payload"
        location = ".".join(str(item) for item in err.get("loc", ())) or "body"
        message = err.get("msg", "Invalid value")
        parts.append(f"{location}: {message}")
    return " | ".join(parts)


class HealthResponse(BaseModel):
    """Response model for GET /health."""

    status: str
    app_name: str
    database: str
    valid_events_count: int
    rejected_events_count: int


class IngestResponse(BaseModel):
    """Response model for POST /webhooks/ingest."""

    status: str
    message: str
    event_id: str | None = None
    record_id: int | None = None
    reason: str | None = None


class ValidEventOut(BaseModel):
    """Stored valid webhook record returned by GET /events/valid."""

    id: int
    event_id: str
    source: str
    event_type: str
    timestamp: str
    payload: dict[str, Any]
    received_at: str


class RejectedEventOut(BaseModel):
    """Stored rejected webhook record returned by GET /events/rejected."""

    id: int
    event_id: str | None
    source: str | None
    raw_payload: str
    failure_reason: str
    rejected_at: str


class ValidEventsListResponse(BaseModel):
    """Wrapper response for GET /events/valid."""

    total: int
    count: int
    events: list[ValidEventOut]


class RejectedEventsListResponse(BaseModel):
    """Wrapper response for GET /events/rejected."""

    total: int
    count: int
    events: list[RejectedEventOut]
