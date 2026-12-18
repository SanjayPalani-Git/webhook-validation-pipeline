# Reliable Webhook & Schema-Validation Pipeline

A clean, modular Python backend service built with **FastAPI**, **Pydantic v2**, and **SQLite**, plus a lightweight **Streamlit** dashboard for testing payloads and inspecting stored vs. rejected webhook events.

## Project Structure

```text
webhook-validation-pipeline/
├── app/
│   ├── __init__.py
│   ├── config.py        # Environment settings and SQLite database path
│   ├── database.py      # Simple SQLite helpers (init, idempotency check, insert, query)
│   ├── schemas.py       # Strict Pydantic input validation & API response models
│   └── main.py          # FastAPI app, lifespan setup, and HTTP routes
├── data/
│   └── .gitkeep         # SQLite file (`webhooks.db`) is created here automatically
├── tests/
│   ├── __init__.py
│   ├── test_webhooks.py     # Pytest suite covering valid, duplicate, broken, and malformed cases
│   └── sample_requests.py   # Runnable script to hit a live local uvicorn server
├── dashboard.py         # Lightweight Streamlit UI connected to FastAPI
├── .env.example         # Example configuration variables
├── requirements.txt     # Python dependencies
└── README.md
```

## How It Works (Step by Step)

1. **`app/config.py`**: Loads optional overrides from `.env` (via `python-dotenv`) and resolves `DATABASE_PATH` (default: `data/webhooks.db`).
2. **`app/database.py`**: Uses Python's built-in `sqlite3` module to create two tables:
   - `valid_events`: stores validated webhooks with a `UNIQUE` constraint on `event_id`.
   - `rejected_events`: isolates malformed JSON or schema-invalid payloads along with `failure_reason` and `rejected_at`.
3. **`app/schemas.py`**: Defines `WebhookEventIn` with strict rules:
   - Unknown top-level keys are forbidden (`extra="forbid"`).
   - `event_id`, `source`, and `event_type` must be non-empty identifiers without spaces.
   - `timestamp` must be a valid ISO-8601 datetime string (normalized to UTC).
   - `payload` must be a non-empty dictionary.
4. **`app/main.py`**:
   - `GET /health`: Confirms SQLite connectivity and returns event counts.
   - `POST /webhooks/ingest`: Reads raw request bytes safely -> parses JSON -> validates with `WebhookEventIn` -> checks `event_id` idempotency -> inserts into `valid_events` (`201`), ignores duplicates (`200`), or isolates failures into `rejected_events` (`400` / `422`) without crashing.
   - `GET /events/valid` and `GET /events/rejected`: Inspect both tables cleanly.
5. **`dashboard.py`**: Connects to the FastAPI backend to display summary metrics, browse both tables, and paste/submit test JSON payloads directly in the browser.

## Setup & Local Run

1. **Create and activate a virtual environment** (recommended):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**:

   ```powershell
   pip install -r requirements.txt
   ```

3. **(Optional) Configure environment variables**:

   ```powershell
   Copy-Item .env.example .env
   ```

4. **Start the FastAPI backend**:

   ```powershell
   uvicorn app.main:app --reload
   ```

   - Interactive API docs (Swagger UI): `http://127.0.0.1:8000/docs`
   - Health check: `http://127.0.0.1:8000/health`

5. **Run the Streamlit dashboard** (in a second terminal):

   ```powershell
   streamlit run dashboard.py
   ```

## Testing

### Option A: Run Automated Pytest Suite

```powershell
pytest -v
```

### Option B: Run the Sample Requests Script Against `uvicorn`

With `uvicorn app.main:app --reload` running in another terminal:

```powershell
python tests/sample_requests.py
```

## Example `POST /webhooks/ingest` Payload

```json
{
  "event_id": "evt_1001",
  "source": "stripe",
  "event_type": "payment.succeeded",
  "timestamp": "2026-12-17T10:30:00Z",
  "payload": {
    "customer_id": "cus_9042",
    "amount_cents": 4900,
    "currency": "usd"
  }
}
```

## Free Cloud Deployment (Render + Streamlit Community Cloud)

1. **Deploy FastAPI Backend on Render**:
   - Create a **New Web Service** (or **New Blueprint** using `render.yaml`) connected to this GitHub repository (`main` branch).
   - Build Command: `pip install -r requirements-api.txt`
   - Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health Check Path: `/health`
   - Note: Render's free tier uses ephemeral storage, so SQLite data resets when the service sleeps or redeploys.
2. **Deploy Streamlit Console on Streamlit Community Cloud**:
   - Create a new app pointing to `dashboard.py` on branch `main`.
   - Under **Advanced settings → Secrets**, add:
     ```toml
     API_BASE_URL = "https://your-render-service.onrender.com"
     ```

