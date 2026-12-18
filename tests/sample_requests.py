"""Runnable sample script to test a live local uvicorn server step by step.

Usage:
    1. Start the API server in one terminal:
       uvicorn app.main:app --reload
    2. Run this script in a second terminal:
       python tests/sample_requests.py
"""

from datetime import datetime, timezone
import json
import os
import uuid

import requests

BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")


def print_result(label: str, response: requests.Response) -> None:
    """Print an HTTP status code and formatted JSON body."""
    print(f"\n=== {label} ===")
    print(f"HTTP {response.status_code}")
    try:
        print(json.dumps(response.json(), indent=2))
    except ValueError:
        print(response.text)


def main() -> None:
    # 1. Check health endpoint
    print_result("1. Health Check (GET /health)", requests.get(f"{BASE_URL}/health", timeout=5))

    # 2. Send a valid webhook event (with a unique event_id each run)
    unique_id = f"evt_sample_{uuid.uuid4().hex[:8]}"
    valid_event = {
        "event_id": unique_id,
        "source": "stripe",
        "event_type": "invoice.paid",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "invoice_id": "in_9981",
            "amount_paid": 7900,
            "currency": "usd",
        },
    }
    print_result(
        "2. Valid Webhook (Expect 201 Accepted)",
        requests.post(f"{BASE_URL}/webhooks/ingest", json=valid_event, timeout=5),
    )

    # 3. Send the exact same valid event again to verify idempotency
    print_result(
        "3. Duplicate Webhook (Expect 200 Duplicate)",
        requests.post(f"{BASE_URL}/webhooks/ingest", json=valid_event, timeout=5),
    )

    # 4. Send a schema-invalid webhook (missing required fields + bad timestamp + empty payload)
    broken_schema_event = {
        "event_id": "evt_broken_schema_001",
        "event_type": "bad event!",
        "timestamp": "not-a-date",
        "payload": {},
    }
    print_result(
        "4. Schema-Broken Webhook (Expect 422 Rejected & Isolated)",
        requests.post(f"{BASE_URL}/webhooks/ingest", json=broken_schema_event, timeout=5),
    )

    # 5. Send malformed JSON text directly to confirm the server does not crash
    malformed_json = '{"event_id": "evt_bad_json", "source": "github", "payload": {'
    print_result(
        "5. Malformed JSON String (Expect 400 Rejected & Isolated)",
        requests.post(
            f"{BASE_URL}/webhooks/ingest",
            data=malformed_json.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=5,
        ),
    )

    # 6. Inspect both SQLite tables via the read endpoints
    print_result("6. Valid Events (GET /events/valid)", requests.get(f"{BASE_URL}/events/valid", timeout=5))
    print_result(
        "7. Rejected Events (GET /events/rejected)",
        requests.get(f"{BASE_URL}/events/rejected", timeout=5),
    )


if __name__ == "__main__":
    main()
