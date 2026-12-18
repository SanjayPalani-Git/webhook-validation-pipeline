"""Enterprise-grade Streamlit console for the Reliable Webhook & Schema-Validation Pipeline."""

from datetime import datetime, timezone
import json
import os
import time
from typing import Any
import uuid

import altair as alt
from dotenv import load_dotenv
import pandas as pd
import requests
import streamlit as st

load_dotenv()

st.set_page_config(
    page_title="HookGuard | Webhook Validation Console",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def resolve_default_api_url() -> str:
    """Resolve API_BASE_URL from environment variables or Streamlit Cloud secrets."""
    env_url = os.getenv("API_BASE_URL")
    if env_url:
        return env_url.rstrip("/")
    try:
        secret_url = st.secrets.get("API_BASE_URL")
        if secret_url:
            return str(secret_url).rstrip("/")
    except Exception:
        pass
    return "http://127.0.0.1:8000"


DEFAULT_API_URL = resolve_default_api_url()


# ---------------------------------------------------------------------------
# Styling (theme-aware using Streamlit CSS variables for dark & light modes)
# ---------------------------------------------------------------------------
def inject_custom_css() -> None:
    """Apply clean SaaS-style cards, status pills, and spacing."""
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.6rem;
            padding-bottom: 2.5rem;
            max-width: 1380px;
        }
        .hg-header {
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            padding: 1.1rem 1.4rem;
            border-radius: 12px;
            background: var(--secondary-background-color);
            border: 1px solid rgba(128, 128, 128, 0.22);
            margin-bottom: 1.1rem;
        }
        .hg-title-row {
            display: flex;
            align-items: center;
            gap: 0.7rem;
        }
        .hg-brand-badge {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: linear-gradient(135deg, #2563eb, #1d4ed8);
            color: #ffffff;
            font-weight: 700;
            font-size: 1rem;
            letter-spacing: 0.03em;
        }
        .hg-title {
            font-size: 1.35rem;
            font-weight: 700;
            margin: 0;
            line-height: 1.2;
        }
        .hg-subtitle {
            font-size: 0.88rem;
            opacity: 0.78;
            margin: 0.2rem 0 0 0;
        }
        .hg-pill {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            padding: 0.35rem 0.75rem;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
            border: 1px solid rgba(128, 128, 128, 0.25);
        }
        .hg-pill-ok {
            background: rgba(16, 185, 129, 0.14);
            color: #10b981;
            border-color: rgba(16, 185, 129, 0.35);
        }
        .hg-pill-err {
            background: rgba(239, 68, 68, 0.14);
            color: #ef4444;
            border-color: rgba(239, 68, 68, 0.35);
        }
        .hg-kpi-card {
            padding: 1rem 1.15rem;
            border-radius: 12px;
            background: var(--secondary-background-color);
            border: 1px solid rgba(128, 128, 128, 0.2);
            height: 100%;
        }
        .hg-kpi-label {
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            opacity: 0.7;
            margin-bottom: 0.35rem;
        }
        .hg-kpi-value {
            font-size: 1.85rem;
            font-weight: 700;
            line-height: 1.1;
            margin-bottom: 0.3rem;
        }
        .hg-kpi-foot {
            font-size: 0.8rem;
            opacity: 0.72;
        }
        .hg-stage-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.55rem;
            margin: 0.75rem 0 0.9rem 0;
        }
        .hg-stage {
            padding: 0.55rem 0.65rem;
            border-radius: 8px;
            font-size: 0.78rem;
            font-weight: 600;
            border: 1px solid rgba(128, 128, 128, 0.22);
            text-align: center;
        }
        .hg-stage-pass {
            background: rgba(16, 185, 129, 0.13);
            border-color: rgba(16, 185, 129, 0.35);
            color: #10b981;
        }
        .hg-stage-warn {
            background: rgba(59, 130, 246, 0.14);
            border-color: rgba(59, 130, 246, 0.35);
            color: #60a5fa;
        }
        .hg-stage-fail {
            background: rgba(239, 68, 68, 0.13);
            border-color: rgba(239, 68, 68, 0.35);
            color: #ef4444;
        }
        .hg-stage-skip {
            opacity: 0.55;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Sample Payload Builders
# ---------------------------------------------------------------------------
def make_valid_sample() -> str:
    """Build a valid sample webhook JSON string with a fresh unique event_id."""
    sample = {
        "event_id": f"evt_{uuid.uuid4().hex[:8]}",
        "source": "stripe",
        "event_type": "payment.succeeded",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "customer_id": "cus_9042",
            "amount_cents": 4900,
            "currency": "usd",
            "plan": "enterprise_monthly",
        },
    }
    return json.dumps(sample, indent=2)


def make_duplicate_sample() -> str:
    """Build a valid webhook payload with a fixed event_id to test idempotency."""
    sample = {
        "event_id": "evt_idempotent_demo_001",
        "source": "shopify",
        "event_type": "order.created",
        "timestamp": "2026-12-17T10:30:00Z",
        "payload": {
            "order_number": 1042,
            "total": 129.99,
            "currency": "usd",
        },
    }
    return json.dumps(sample, indent=2)


def make_broken_schema_sample() -> str:
    """Build a syntactically valid JSON payload that violates strict Pydantic rules."""
    sample = {
        "event_id": "x",
        "event_type": "bad event type!",
        "timestamp": "not-a-valid-timestamp",
        "payload": {},
    }
    return json.dumps(sample, indent=2)


def make_malformed_json_sample() -> str:
    """Return intentionally broken JSON syntax to verify quarantine handling."""
    return '{"event_id": "evt_broken_json", "source": "github", "payload": {'


# ---------------------------------------------------------------------------
# API Client Helpers
# ---------------------------------------------------------------------------
def fetch_json(url: str, timeout: float = 30.0) -> tuple[dict[str, Any] | None, str | None]:
    """Perform a GET request and return `(data, error_message)`."""
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        return response.json(), None
    except requests.exceptions.Timeout:
        return None, (
            f"Timed out waiting for `{url}`. If hosted on Render's free tier, "
            "the backend may be waking from sleep—click Sync Now in a few seconds."
        )
    except requests.exceptions.ConnectionError:
        return None, f"Cannot connect to FastAPI backend at `{url}`."
    except requests.exceptions.RequestException as exc:
        return None, f"Request failed: {exc}"


def post_webhook(api_base_url: str, raw_body: str) -> dict[str, Any]:
    """Submit raw body to POST /webhooks/ingest and capture status, body, and latency."""
    started = time.perf_counter()
    try:
        resp = requests.post(
            f"{api_base_url}/webhooks/ingest",
            data=raw_body.encode("utf-8"),
            headers={"Content-Type": "application/json"},
            timeout=30.0,
        )
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        try:
            payload = resp.json()
        except ValueError:
            payload = {"raw_text": resp.text}
        return {
            "ok": True,
            "status_code": resp.status_code,
            "latency_ms": elapsed_ms,
            "body": payload,
            "sent_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
        }
    except requests.exceptions.RequestException as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        return {
            "ok": False,
            "error": str(exc),
            "latency_ms": elapsed_ms,
            "sent_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
        }


# ---------------------------------------------------------------------------
# UI Rendering Helpers
# ---------------------------------------------------------------------------
def render_kpi_card(label: str, value: str, footnote: str, accent: str = "") -> None:
    """Render a clean KPI telemetry card."""
    style = f' style="color: {accent};"' if accent else ""
    st.markdown(
        f"""
        <div class="hg-kpi-card">
            <div class="hg-kpi-label">{label}</div>
            <div class="hg-kpi-value"{style}>{value}</div>
            <div class="hg-kpi-foot">{footnote}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_pipeline_trace(result: dict[str, Any]) -> None:
    """Visualize which pipeline stages passed or halted for the latest test request."""
    code = result.get("status_code")
    outcome = result.get("body", {}).get("status")

    if code == 201 and outcome == "accepted":
        stages = [
            ("1. JSON Parse", "pass"),
            ("2. Schema Check", "pass"),
            ("3. Idempotency", "pass"),
            ("4. Valid Store", "pass"),
        ]
    elif code == 200 and outcome == "duplicate":
        stages = [
            ("1. JSON Parse", "pass"),
            ("2. Schema Check", "pass"),
            ("3. Duplicate Hit", "warn"),
            ("4. Write Skipped", "skip"),
        ]
    elif code == 400:
        stages = [
            ("1. JSON Parse", "fail"),
            ("2. Schema Check", "skip"),
            ("3. Idempotency", "skip"),
            ("4. Quarantined", "warn"),
        ]
    else:
        stages = [
            ("1. JSON Parse", "pass"),
            ("2. Schema Check", "fail"),
            ("3. Idempotency", "skip"),
            ("4. Quarantined", "warn"),
        ]

    cells = "".join(
        f'<div class="hg-stage hg-stage-{state}">{title}</div>'
        for title, state in stages
    )
    st.markdown(f'<div class="hg-stage-grid">{cells}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# App Layout
# ---------------------------------------------------------------------------
inject_custom_css()

if "payload_text" not in st.session_state:
    st.session_state["payload_text"] = make_valid_sample()
if "last_ingest_result" not in st.session_state:
    st.session_state["last_ingest_result"] = None

with st.sidebar:
    st.markdown("### Console Settings")
    api_base_url = st.text_input(
        "FastAPI Endpoint",
        value=DEFAULT_API_URL,
        help="Base URL where the FastAPI service is running.",
    ).rstrip("/")

    row_limit = st.selectbox(
        "Table Fetch Limit",
        options=[50, 100, 250, 500],
        index=1,
        help="Maximum rows fetched per table.",
    )

    if st.button("Sync Now", width="stretch"):
        pass

    st.divider()
    st.markdown("### Quick Links")
    st.markdown(f"- [Swagger API Docs]({api_base_url}/docs)")
    st.markdown(f"- [Health Endpoint]({api_base_url}/health)")
    st.markdown(f"- [Valid Events JSON]({api_base_url}/events/valid)")
    st.markdown(f"- [Rejected Events JSON]({api_base_url}/events/rejected)")

    st.divider()
    st.caption("Service Stack: FastAPI · Pydantic v2 · SQLite (WAL) · Streamlit")

# Check health early so the header pill shows live status
health_data, health_error = fetch_json(f"{api_base_url}/health")
is_online = health_error is None

status_pill = (
    '<span class="hg-pill hg-pill-ok">● API Connected · SQLite Ready</span>'
    if is_online
    else '<span class="hg-pill hg-pill-err">● Backend Offline</span>'
)

st.markdown(
    f"""
    <div class="hg-header">
        <div class="hg-title-row">
            <div class="hg-brand-badge">HG</div>
            <div>
                <div class="hg-title">HookGuard Ingestion Console</div>
                <div class="hg-subtitle">
                    Reliable Webhook Validation, Idempotency Enforcement &amp; Error Isolation
                </div>
            </div>
        </div>
        <div>{status_pill}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not is_online:
    st.error(
        f"{health_error} Start the backend with `uvicorn app.main:app --reload` and click **Sync Now**."
    )
    st.stop()

# Fetch live event tables once per run (we also re-fetch if a POST executes below?
# Wait: run simulator POST handling? No, Streamlit widgets execute top-to-bottom.
# Wait: if Simulator runs inside Tab 2, clicking Send Webhook runs on this rerun!
# Let's handle any queued action or render Simulator cleanly so metrics reflect latest DB.)
valid_count = int(health_data.get("valid_events_count", 0))
rejected_count = int(health_data.get("rejected_events_count", 0))
total_count = valid_count + rejected_count
acceptance_rate = (valid_count / total_count * 100.0) if total_count > 0 else 100.0

kpi_cols = st.columns(4)
with kpi_cols[0]:
    render_kpi_card("Total Processed", f"{total_count:,}", "All ingested webhook deliveries")
with kpi_cols[1]:
    render_kpi_card("Valid Events", f"{valid_count:,}", "Persisted & deduplicated", "#10b981")
with kpi_cols[2]:
    render_kpi_card("Rejected Events", f"{rejected_count:,}", "Quarantined with reason", "#f59e0b")
with kpi_cols[3]:
    render_kpi_card("Acceptance Rate", f"{acceptance_rate:.1f}%", "Schema compliance ratio", "#3b82f6")

st.write("")

# Fetch table payloads for Explorer & Overview
valid_data, valid_err = fetch_json(f"{api_base_url}/events/valid?limit={row_limit}")
rejected_data, rejected_err = fetch_json(f"{api_base_url}/events/rejected?limit={row_limit}")
valid_rows: list[dict[str, Any]] = valid_data.get("events", []) if valid_data else []
rejected_rows: list[dict[str, Any]] = rejected_data.get("events", []) if rejected_data else []

tab_simulator, tab_explorer, tab_contract = st.tabs(
    [
        "⚡ Webhook Simulator",
        f"📊 Event Explorer ({total_count})",
        "📐 Schema Contract",
    ]
)

# ---------------------------------------------------------------------------
# TAB 1: Webhook Simulator (Request Builder + Live Pipeline Trace)
# ---------------------------------------------------------------------------
with tab_simulator:
    st.markdown("#### Test Live Ingestion (`POST /webhooks/ingest`)")
    st.caption(
        "Load a preset scenario or paste custom JSON to observe schema enforcement, "
        "idempotency deduplication, and error isolation in real time."
    )

    preset_cols = st.columns(5)
    if preset_cols[0].button("Valid Sample", width="stretch"):
        st.session_state["payload_text"] = make_valid_sample()
    if preset_cols[1].button("Duplicate ID", width="stretch"):
        st.session_state["payload_text"] = make_duplicate_sample()
    if preset_cols[2].button("Schema Violation", width="stretch"):
        st.session_state["payload_text"] = make_broken_schema_sample()
    if preset_cols[3].button("Malformed JSON", width="stretch"):
        st.session_state["payload_text"] = make_malformed_json_sample()
    if preset_cols[4].button("Format JSON", width="stretch"):
        try:
            parsed = json.loads(st.session_state["payload_text"])
            st.session_state["payload_text"] = json.dumps(parsed, indent=2)
        except json.JSONDecodeError:
            st.toast("Cannot format: body is not valid JSON.", icon="⚠️")

    sim_left, sim_right = st.columns([1.15, 1], gap="large")

    with sim_left:
        st.markdown("**Request Body** `application/json`")
        raw_payload_input = st.text_area(
            "Webhook JSON Body",
            key="payload_text",
            height=290,
            label_visibility="collapsed",
        )
        send_clicked = st.button("Send Webhook", type="primary", width="stretch")

        if send_clicked:
            st.session_state["last_ingest_result"] = post_webhook(api_base_url, raw_payload_input)
            # Rerun immediately so top KPI cards and Event Explorer reflect the new DB row
            st.rerun()

    with sim_right:
        st.markdown("**Pipeline Execution & Response**")
        last_result = st.session_state.get("last_ingest_result")

        if not last_result:
            st.info(
                "Click **Send Webhook** to execute the pipeline and inspect stage results, "
                "HTTP status, round-trip latency, and JSON output."
            )
        elif not last_result.get("ok"):
            st.error(f"Request failed ({last_result.get('latency_ms', 0):.1f} ms): {last_result.get('error')}")
        else:
            status_code = last_result["status_code"]
            latency_ms = last_result["latency_ms"]
            resp_body = last_result["body"]
            outcome = resp_body.get("status")

            render_pipeline_trace(last_result)

            if status_code == 201 and outcome == "accepted":
                st.success(
                    f"**HTTP {status_code} Accepted** · Stored in `valid_events` "
                    f"(Record #{resp_body.get('record_id')}) · `{latency_ms:.1f} ms`"
                )
            elif status_code == 200 and outcome == "duplicate":
                st.info(
                    f"**HTTP {status_code} Duplicate** · Idempotency guard ignored repeat "
                    f"`{resp_body.get('event_id')}` · `{latency_ms:.1f} ms`"
                )
            else:
                st.warning(
                    f"**HTTP {status_code} Quarantined** · Isolated in `rejected_events` "
                    f"(Record #{resp_body.get('record_id')}) · `{latency_ms:.1f} ms`"
                )

            if resp_body.get("reason"):
                st.caption(f"**Failure Reason:** {resp_body['reason']}")

            st.json(resp_body)

# ---------------------------------------------------------------------------
# TAB 2: Event Explorer (Analytics + Filterable Tables + Record Inspector)
# ---------------------------------------------------------------------------
with tab_explorer:
    if valid_err or rejected_err:
        st.error(valid_err or rejected_err)
    else:
        # Telemetry breakdown charts when data is available
        if total_count > 0:
            chart_left, chart_right = st.columns(2, gap="large")

            with chart_left:
                st.markdown("**Ingestion Outcome Mix**")
                mix_df = pd.DataFrame(
                    [
                        {"Outcome": "Valid", "Count": valid_count},
                        {"Outcome": "Rejected", "Count": rejected_count},
                    ]
                )
                mix_chart = (
                    alt.Chart(mix_df)
                    .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6)
                    .encode(
                        x=alt.X("Count:Q", title="Events"),
                        y=alt.Y("Outcome:N", sort="-x", title=None),
                        color=alt.Color(
                            "Outcome:N",
                            scale=alt.Scale(
                                domain=["Valid", "Rejected"],
                                range=["#10b981", "#f59e0b"],
                            ),
                            legend=None,
                        ),
                        tooltip=["Outcome", "Count"],
                    )
                    .properties(height=135)
                )
                st.altair_chart(mix_chart, width="stretch")

            with chart_right:
                st.markdown("**Events by Source**")
                source_counts: dict[str, int] = {}
                for row in valid_rows:
                    src = row.get("source") or "unknown"
                    source_counts[src] = source_counts.get(src, 0) + 1
                for row in rejected_rows:
                    src = row.get("source") or "(missing/unparsed)"
                    source_counts[src] = source_counts.get(src, 0) + 1

                src_df = pd.DataFrame(
                    [{"Source": k, "Events": v} for k, v in source_counts.items()]
                )
                src_chart = (
                    alt.Chart(src_df)
                    .mark_bar(cornerRadiusTopRight=6, cornerRadiusBottomRight=6, color="#3b82f6")
                    .encode(
                        x=alt.X("Events:Q", title="Events"),
                        y=alt.Y("Source:N", sort="-x", title=None),
                        tooltip=["Source", "Events"],
                    )
                    .properties(height=135)
                )
                st.altair_chart(src_chart, width="stretch")

            st.divider()

        # Search & Source Filter Bar
        filter_cols = st.columns([2, 1])
        search_query = filter_cols[0].text_input(
            "Search Events",
            placeholder="Filter by event_id, event_type, source, or failure reason...",
        ).strip().lower()

        all_sources = sorted(
            {
                row.get("source") or "(none)"
                for row in (valid_rows + rejected_rows)
            }
        )
        selected_source = filter_cols[1].selectbox(
            "Filter by Source",
            options=["All Sources"] + all_sources,
        )

        def matches_filters(row: dict[str, Any]) -> bool:
            row_source = row.get("source") or "(none)"
            if selected_source != "All Sources" and row_source != selected_source:
                return False
            if not search_query:
                return True
            haystack = json.dumps(row, ensure_ascii=False).lower()
            return search_query in haystack

        filtered_valid = [row for row in valid_rows if matches_filters(row)]
        filtered_rejected = [row for row in rejected_rows if matches_filters(row)]

        sub_valid, sub_rejected = st.tabs(
            [
                f"Valid Events ({len(filtered_valid)})",
                f"Rejected Quarantine ({len(filtered_rejected)})",
            ]
        )

        with sub_valid:
            if not filtered_valid:
                st.info("No matching valid events found.")
            else:
                display_valid = pd.DataFrame(
                    [
                        {
                            "ID": row["id"],
                            "Event ID": row["event_id"],
                            "Source": row["source"],
                            "Event Type": row["event_type"],
                            "Event Timestamp": row["timestamp"],
                            "Received At": row["received_at"],
                            "Payload": json.dumps(row["payload"], ensure_ascii=False),
                        }
                        for row in filtered_valid
                    ]
                )
                st.dataframe(display_valid, width="stretch", hide_index=True)

                with st.expander("Inspect Valid Record JSON", expanded=False):
                    valid_options = {
                        f"#{row['id']} · {row['event_id']} ({row['source']})": row
                        for row in filtered_valid
                    }
                    chosen_label = st.selectbox(
                        "Select Valid Record",
                        options=list(valid_options.keys()),
                    )
                    st.json(valid_options[chosen_label])

        with sub_rejected:
            if not filtered_rejected:
                st.info("No matching rejected events found.")
            else:
                display_rejected = pd.DataFrame(
                    [
                        {
                            "ID": row["id"],
                            "Rejected At": row["rejected_at"],
                            "Event ID": row["event_id"] or "—",
                            "Source": row["source"] or "—",
                            "Failure Reason": row["failure_reason"],
                            "Raw Payload": row["raw_payload"],
                        }
                        for row in filtered_rejected
                    ]
                )
                st.dataframe(display_rejected, width="stretch", hide_index=True)

                with st.expander("Inspect Quarantined Payload & Error", expanded=True):
                    rej_options = {
                        f"#{row['id']} · {row['event_id'] or 'unparsed'} ({row['rejected_at']})": row
                        for row in filtered_rejected
                    }
                    chosen_rej = st.selectbox(
                        "Select Rejected Record",
                        options=list(rej_options.keys()),
                    )
                    rec = rej_options[chosen_rej]
                    st.error(f"**Failure Reason:** {rec['failure_reason']}")
                    st.code(rec["raw_payload"], language="json")

# ---------------------------------------------------------------------------
# TAB 3: Schema Contract & API Reference
# ---------------------------------------------------------------------------
with tab_contract:
    st.markdown("#### Strict Ingestion Schema (`WebhookEventIn`)")
    st.caption("Enforced via Pydantic v2 with `extra='forbid'` before any database write.")

    contract_df = pd.DataFrame(
        [
            {
                "Field": "event_id",
                "Type": "string",
                "Required": "Yes",
                "Validation Rules": "3–128 chars; letters, digits, `.`, `_`, `-` only; UNIQUE idempotency key",
            },
            {
                "Field": "source",
                "Type": "string",
                "Required": "Yes",
                "Validation Rules": "2–64 chars; letters, digits, `.`, `_`, `-` only",
            },
            {
                "Field": "event_type",
                "Type": "string",
                "Required": "Yes",
                "Validation Rules": "3–100 chars; letters, digits, `.`, `_`, `-` only",
            },
            {
                "Field": "timestamp",
                "Type": "ISO-8601 string",
                "Required": "Yes",
                "Validation Rules": "Valid ISO datetime string (numeric timestamps rejected; normalized to UTC)",
            },
            {
                "Field": "payload",
                "Type": "object (dict)",
                "Required": "Yes",
                "Validation Rules": "JSON dictionary with at least 1 key",
            },
        ]
    )
    st.dataframe(contract_df, width="stretch", hide_index=True)

    st.markdown("#### Backend Endpoints")
    endpoints_df = pd.DataFrame(
        [
            {"Method": "GET", "Path": "/health", "Purpose": "Database connectivity & live event counters"},
            {"Method": "POST", "Path": "/webhooks/ingest", "Purpose": "Validate, deduplicate, store or quarantine webhook"},
            {"Method": "GET", "Path": "/events/valid", "Purpose": "List accepted events ordered newest first"},
            {"Method": "GET", "Path": "/events/rejected", "Purpose": "List quarantined events with exact failure reasons"},
        ]
    )
    st.dataframe(endpoints_df, width="stretch", hide_index=True)
