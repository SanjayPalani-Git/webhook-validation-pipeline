"""FastAPI application and endpoints for the Webhook & Schema-Validation Pipeline."""

from contextlib import asynccontextmanager
import json
from pathlib import Path
import sqlite3

from fastapi import FastAPI, Query, Request, status
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import APP_NAME, DATABASE_PATH
from app.database import (
    event_exists,
    fetch_rejected_events,
    fetch_valid_events,
    get_event_counts,
    init_db,
    insert_rejected_event,
    insert_valid_event,
)
from app.schemas import (
    HealthResponse,
    IngestResponse,
    RejectedEventsListResponse,
    ValidEventsListResponse,
    WebhookEventIn,
    format_validation_error,
)


def create_app(db_path: Path = DATABASE_PATH) -> FastAPI:
    """Create and configure the FastAPI application instance."""

    @asynccontextmanager
    async def lifespan(fastapi_app: FastAPI):
        # Ensure SQLite tables exist before serving any requests
        init_db(fastapi_app.state.db_path)
        yield

    fastapi_app = FastAPI(
        title=APP_NAME,
        description=(
            "Receives incoming webhook JSON payloads, validates strict schemas with Pydantic, "
            "enforces event_id idempotency, and isolates invalid payloads in SQLite."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    fastapi_app.state.db_path = db_path
    # Also initialize eagerly so direct TestClient usage without context manager works smoothly
    init_db(db_path)

    @fastapi_app.get("/", tags=["Health"])
    def root() -> dict[str, str]:
        """Provide service metadata and links to health and interactive API docs."""
        return {
            "service": APP_NAME,
            "status": "running",
            "health": "/health",
            "docs": "/docs",
        }

    @fastapi_app.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check(request: Request) -> HealthResponse:
        """Verify the API and SQLite database are reachable and return current counts."""
        counts = get_event_counts(request.app.state.db_path)
        return HealthResponse(
            status="ok",
            app_name=APP_NAME,
            database="connected",
            valid_events_count=counts["valid_events"],
            rejected_events_count=counts["rejected_events"],
        )

    @fastapi_app.post(
        "/webhooks/ingest",
        response_model=IngestResponse,
        tags=["Webhooks"],
    )
    async def ingest_webhook(request: Request) -> JSONResponse:
        """Validate, deduplicate, and store an incoming webhook payload.

        Any malformed JSON or schema-validation failure is captured and saved into
        `rejected_events` instead of crashing or returning an unhandled 500 error.
        """
        current_db: Path = request.app.state.db_path
        raw_bytes = await request.body()

        # Step 1: Decode raw bytes to UTF-8 text safely
        try:
            raw_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            reason = f"Invalid UTF-8 request body: {exc}"
            rejected_id = insert_rejected_event(
                raw_payload=raw_bytes.decode("utf-8", errors="replace"),
                failure_reason=reason,
                db_path=current_db,
            )
            body = IngestResponse(
                status="rejected",
                message="Payload rejected and isolated.",
                record_id=rejected_id,
                reason=reason,
            )
            return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=body.model_dump())

        # Step 2: Parse JSON safely without letting malformed JSON bypass isolation
        try:
            parsed_data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            reason = f"Malformed JSON: {exc.msg} (line {exc.lineno}, column {exc.colno})"
            rejected_id = insert_rejected_event(
                raw_payload=raw_text,
                failure_reason=reason,
                db_path=current_db,
            )
            body = IngestResponse(
                status="rejected",
                message="Malformed JSON isolated in rejected_events.",
                record_id=rejected_id,
                reason=reason,
            )
            return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=body.model_dump())

        # Step 3: Ensure top-level JSON value is an object/dictionary
        if not isinstance(parsed_data, dict):
            reason = f"Expected a JSON object, got {type(parsed_data).__name__}."
            rejected_id = insert_rejected_event(
                raw_payload=raw_text,
                failure_reason=reason,
                db_path=current_db,
            )
            body = IngestResponse(
                status="rejected",
                message="Payload rejected and isolated.",
                record_id=rejected_id,
                reason=reason,
            )
            return JSONResponse(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                content=body.model_dump(),
            )

        # Pull optional metadata for easier debugging if validation fails
        raw_event_id = (
            str(parsed_data["event_id"]) if parsed_data.get("event_id") is not None else None
        )
        raw_source = str(parsed_data["source"]) if parsed_data.get("source") is not None else None

        # Step 4: Validate strict schema rules with Pydantic
        try:
            validated_event = WebhookEventIn.model_validate(parsed_data)
        except ValidationError as exc:
            reason = format_validation_error(exc)
            rejected_id = insert_rejected_event(
                raw_payload=json.dumps(parsed_data, ensure_ascii=False),
                failure_reason=reason,
                event_id=raw_event_id,
                source=raw_source,
                db_path=current_db,
            )
            body = IngestResponse(
                status="rejected",
                message="Schema validation failed; payload isolated in rejected_events.",
                event_id=raw_event_id,
                record_id=rejected_id,
                reason=reason,
            )
            return JSONResponse(
                status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
                content=body.model_dump(),
            )

        # Step 5: Idempotency check so duplicate event_id deliveries do not create duplicate rows
        if event_exists(validated_event.event_id, db_path=current_db):
            body = IngestResponse(
                status="duplicate",
                message="Duplicate event_id detected; duplicate delivery ignored.",
                event_id=validated_event.event_id,
            )
            return JSONResponse(status_code=status.HTTP_200_OK, content=body.model_dump())

        # Step 6: Persist the valid event (also guard against concurrent duplicate inserts)
        try:
            record_id = insert_valid_event(
                event_id=validated_event.event_id,
                source=validated_event.source,
                event_type=validated_event.event_type,
                event_timestamp=validated_event.timestamp.isoformat(),
                payload=validated_event.payload,
                db_path=current_db,
            )
        except sqlite3.IntegrityError:
            body = IngestResponse(
                status="duplicate",
                message="Duplicate event_id detected; duplicate delivery ignored.",
                event_id=validated_event.event_id,
            )
            return JSONResponse(status_code=status.HTTP_200_OK, content=body.model_dump())

        body = IngestResponse(
            status="accepted",
            message="Webhook event validated and stored.",
            event_id=validated_event.event_id,
            record_id=record_id,
        )
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=body.model_dump())

    @fastapi_app.get(
        "/events/valid",
        response_model=ValidEventsListResponse,
        tags=["Events"],
    )
    def list_valid_events(
        request: Request,
        limit: int = Query(default=100, ge=1, le=1000, description="Max records to return."),
    ) -> ValidEventsListResponse:
        """Return stored valid webhook events, newest first."""
        current_db: Path = request.app.state.db_path
        events = fetch_valid_events(limit=limit, db_path=current_db)
        counts = get_event_counts(current_db)
        return ValidEventsListResponse(
            total=counts["valid_events"],
            count=len(events),
            events=events,
        )

    @fastapi_app.get(
        "/events/rejected",
        response_model=RejectedEventsListResponse,
        tags=["Events"],
    )
    def list_rejected_events(
        request: Request,
        limit: int = Query(default=100, ge=1, le=1000, description="Max records to return."),
    ) -> RejectedEventsListResponse:
        """Return isolated invalid/malformed webhook events, newest first."""
        current_db: Path = request.app.state.db_path
        events = fetch_rejected_events(limit=limit, db_path=current_db)
        counts = get_event_counts(current_db)
        return RejectedEventsListResponse(
            total=counts["rejected_events"],
            count=len(events),
            events=events,
        )

    return fastapi_app


# Default ASGI app for running `uvicorn app.main:app --reload`
app = create_app()
