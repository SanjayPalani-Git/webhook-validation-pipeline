"""Automated pytest suite for webhook ingestion, idempotency, and error isolation."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    """Create a TestClient backed by an isolated temporary SQLite database."""
    test_db_path = tmp_path / "test_webhooks.db"
    test_app = create_app(db_path=test_db_path)
    with TestClient(test_app) as test_client:
        yield test_client


def make_valid_payload(event_id: str = "evt_test_001") -> dict:
    """Return a clean, schema-compliant webhook payload for reuse across tests."""
    return {
        "event_id": event_id,
        "source": "stripe",
        "event_type": "payment.succeeded",
        "timestamp": "2026-12-17T10:30:00Z",
        "payload": {
            "customer_id": "cus_123",
            "amount_cents": 2500,
            "currency": "usd",
        },
    }


def test_health_check_starts_empty(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["valid_events_count"] == 0
    assert data["rejected_events_count"] == 0


def test_ingest_valid_webhook_and_read_back(client: TestClient) -> None:
    payload = make_valid_payload("evt_valid_100")

    ingest_resp = client.post("/webhooks/ingest", json=payload)
    assert ingest_resp.status_code == 201
    ingest_data = ingest_resp.json()
    assert ingest_data["status"] == "accepted"
    assert ingest_data["event_id"] == "evt_valid_100"
    assert ingest_data["record_id"] == 1

    valid_resp = client.get("/events/valid")
    assert valid_resp.status_code == 200
    valid_data = valid_resp.json()
    assert valid_data["total"] == 1
    assert valid_data["count"] == 1
    assert valid_data["events"][0]["event_id"] == "evt_valid_100"
    assert valid_data["events"][0]["payload"]["amount_cents"] == 2500


def test_duplicate_event_id_is_idempotent(client: TestClient) -> None:
    payload = make_valid_payload("evt_dup_200")

    first_resp = client.post("/webhooks/ingest", json=payload)
    assert first_resp.status_code == 201
    assert first_resp.json()["status"] == "accepted"

    # Send the exact same event_id a second time
    second_resp = client.post("/webhooks/ingest", json=payload)
    assert second_resp.status_code == 200
    second_data = second_resp.json()
    assert second_data["status"] == "duplicate"
    assert second_data["event_id"] == "evt_dup_200"

    # Confirm only 1 row exists in valid_events and 0 in rejected_events
    valid_resp = client.get("/events/valid")
    assert valid_resp.json()["total"] == 1

    rejected_resp = client.get("/events/rejected")
    assert rejected_resp.json()["total"] == 0


def test_schema_validation_failure_is_isolated(client: TestClient) -> None:
    broken_payload = {
        "event_id": "evt_bad_300",
        # Missing `source`
        "event_type": "invalid event type!",
        "timestamp": "not-a-timestamp",
        "payload": {},
        "unexpected_extra": "should_fail_extra_forbid",
    }

    ingest_resp = client.post("/webhooks/ingest", json=broken_payload)
    assert ingest_resp.status_code == 422
    ingest_data = ingest_resp.json()
    assert ingest_data["status"] == "rejected"
    assert ingest_data["event_id"] == "evt_bad_300"
    assert ingest_data["reason"]

    rejected_resp = client.get("/events/rejected")
    assert rejected_resp.status_code == 200
    rejected_data = rejected_resp.json()
    assert rejected_data["total"] == 1

    record = rejected_data["events"][0]
    assert record["event_id"] == "evt_bad_300"
    assert "source" in record["failure_reason"]
    assert record["rejected_at"]


def test_malformed_json_is_isolated_without_crashing(client: TestClient) -> None:
    malformed_body = '{"event_id": "evt_broken", "source": "github", "payload": {'

    bad_resp = client.post(
        "/webhooks/ingest",
        content=malformed_body,
        headers={"Content-Type": "application/json"},
    )
    assert bad_resp.status_code == 400
    bad_data = bad_resp.json()
    assert bad_data["status"] == "rejected"
    assert "Malformed JSON" in bad_data["reason"]

    # Confirm the malformed string was saved in rejected_events
    rejected_resp = client.get("/events/rejected")
    assert rejected_resp.json()["total"] == 1
    assert rejected_resp.json()["events"][0]["raw_payload"] == malformed_body

    # Confirm the server continues serving valid events cleanly afterward
    good_resp = client.post("/webhooks/ingest", json=make_valid_payload("evt_after_bad"))
    assert good_resp.status_code == 201


def test_non_object_json_is_rejected(client: TestClient) -> None:
    resp = client.post(
        "/webhooks/ingest",
        content='["not", "a", "dictionary"]',
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 422
    assert resp.json()["status"] == "rejected"
    assert "Expected a JSON object" in resp.json()["reason"]
