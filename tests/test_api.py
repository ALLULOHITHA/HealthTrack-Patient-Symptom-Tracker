"""Automated tests for HealthTrack REST APIs, database persistence, and validation."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from backend.app import create_app
from backend.database import create_connection
from backend.services import create_symptom_log
from seed import seed_demo_data


def test_application_starts_successfully(client):
    """1. Application starts and serves both dashboard HTML and health endpoint."""
    health_resp = client.get("/api/health")
    assert health_resp.status_code == 200
    assert health_resp.get_json()["status"] == "ok"

    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert b"HealthTrack" in home_resp.data


def test_valid_symptom_submission_returns_201(client):
    """2. Valid symptom submission returns HTTP 201 and expected response schema."""
    resp = client.post(
        "/api/patients/PAT001/symptoms",
        json={"symptom_description": "Mild headache", "severity": 5},
    )
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["message"] == "Symptom logged successfully"
    data = body["data"]
    assert isinstance(data["id"], int)
    assert data["patient_id"] == "PAT001"
    assert data["symptom_description"] == "Mild headache"
    assert data["severity"] == 5
    parsed_ts = datetime.fromisoformat(data["timestamp"])
    assert parsed_ts.tzinfo == timezone.utc


@pytest.mark.parametrize("boundary_severity", [1, 10])
def test_severity_boundaries_1_and_10_accepted(client, boundary_severity):
    """Severity boundary values 1 and 10 are accepted with HTTP 201."""
    resp = client.post(
        "/api/patients/PAT001/symptoms",
        json={"symptom_description": f"Boundary test {boundary_severity}", "severity": boundary_severity},
    )
    assert resp.status_code == 201
    assert resp.get_json()["data"]["severity"] == boundary_severity


def test_symptom_is_stored_in_sqlite(client, db_path):
    """3. Submitted symptom is actually persisted in the SQLite symptom_logs table."""
    resp = client.post(
        "/api/patients/PAT001/symptoms",
        json={"symptom_description": "Mild sore throat", "severity": 3},
    )
    assert resp.status_code == 201

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, patient_id, symptom_description, severity, timestamp FROM symptom_logs"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["patient_id"] == "PAT001"
        assert rows[0]["symptom_description"] == "Mild sore throat"
        assert rows[0]["severity"] == 3
    finally:
        conn.close()


@pytest.mark.parametrize(
    "payload",
    [
        {"symptom_description": "", "severity": 5},  # 4. Empty description
        {"symptom_description": "   \t\n  ", "severity": 5},  # 5. Whitespace-only description
        {"severity": 5},  # 6. Missing description
        {"symptom_description": "Headache"},  # 7. Missing severity
        {"symptom_description": "Headache", "severity": 0},  # 8. Severity 0
        {"symptom_description": "Headache", "severity": -1},  # Negative severity
        {"symptom_description": "Headache", "severity": 11},  # 9. Severity 11
        {"symptom_description": "Headache", "severity": "high"},  # 10a. String severity
        {"symptom_description": "Headache", "severity": "7"},  # 10b. Numeric string severity
        {"symptom_description": "Headache", "severity": 7.5},  # 11a. Float severity
        {"symptom_description": "Headache", "severity": 7.0},  # 11b. Whole float severity
        {"symptom_description": "Headache", "severity": True},  # 12a. Boolean True severity
        {"symptom_description": "Headache", "severity": False},  # 12b. Boolean False severity
        {"symptom_description": "Headache", "severity": 5, "extra": "unexpected"},  # Unexpected field
    ],
)
def test_invalid_symptom_payloads_rejected(client, payload):
    """4–12. Validation rejects invalid descriptions, severities, and unexpected fields with HTTP 400."""
    resp = client.post("/api/patients/PAT001/symptoms", json=payload)
    assert resp.status_code == 400
    body = resp.get_json()
    assert "error" in body and isinstance(body["error"], str) and len(body["error"]) > 0


@pytest.mark.parametrize(
    "raw_body",
    [
        "{invalid json",
        "",
        "[]",
        '"just a string"',
        "null",
    ],
)
def test_invalid_json_is_rejected(client, raw_body):
    """13. Malformed or non-object JSON payloads are rejected with HTTP 400."""
    resp = client.post(
        "/api/patients/PAT001/symptoms",
        data=raw_body,
        content_type="application/json",
    )
    assert resp.status_code == 400
    assert "error" in resp.get_json()


@pytest.mark.parametrize(
    "invalid_patient_id",
    [
        "PAT 001",
        "PAT@001",
        "PAT!1",
        "%20%20",
    ],
)
def test_invalid_patient_ids_rejected(client, invalid_patient_id):
    """Invalid patient IDs are rejected with HTTP 400."""
    resp_get = client.get(f"/api/patients/{invalid_patient_id}/symptoms")
    assert resp_get.status_code == 400

    resp_post = client.post(
        f"/api/patients/{invalid_patient_id}/symptoms",
        json={"symptom_description": "Cough", "severity": 2},
    )
    assert resp_post.status_code == 400


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/patients//symptoms"),
        ("POST", "/api/patients//symptoms"),
        ("GET", "/api/patients/symptoms"),
        ("POST", "/api/patients/symptoms"),
        ("GET", "/api/patients//symptoms/trends"),
    ],
)
def test_missing_patient_id_path_returns_400(client, method, path):
    """Requests with an empty or omitted patient_id segment return HTTP 400 JSON."""
    if method == "POST":
        resp = client.post(path, json={"symptom_description": "Cough", "severity": 2})
    else:
        resp = client.get(path)
    assert resp.status_code == 400
    assert resp.get_json()["error"] == "Patient ID is required."


def test_timestamp_always_includes_microseconds_and_utc_offset(client, db_path):
    """Timestamps maintain uniform microsecond ISO 8601 UTC formatting even at microsecond=0."""
    conn = create_connection(db_path)
    try:
        zero_us = datetime(2026, 12, 10, 10, 0, 0, 0, tzinfo=timezone.utc)
        entry = create_symptom_log(conn, "PAT001", "Exact second", 4, timestamp_override=zero_us)
        assert entry.timestamp == "2026-12-10T10:00:00.000000+00:00"
    finally:
        conn.close()


def test_oversized_payload_returns_413_json(client):
    """Payloads exceeding the 64 KB limit return structured HTTP 413 JSON."""
    huge_payload = json.dumps({"symptom_description": "A" * (70 * 1024), "severity": 5})
    resp = client.post(
        "/api/patients/PAT001/symptoms",
        data=huge_payload,
        content_type="application/json",
    )
    assert resp.status_code == 413
    assert "error" in resp.get_json()


def test_five_records_stored_with_unique_timestamps(client):
    """14 & 15. Five rapid consecutive records for one patient are stored with five unique timestamps."""
    timestamps = []
    for idx in range(5):
        resp = client.post(
            "/api/patients/PAT001/symptoms",
            json={
                "symptom_description": f"Symptom entry {idx + 1}",
                "severity": (idx % 10) + 1,
            },
        )
        assert resp.status_code == 201
        timestamps.append(resp.get_json()["data"]["timestamp"])

    assert len(timestamps) == 5
    assert len(set(timestamps)) == 5

    list_resp = client.get("/api/patients/PAT001/symptoms")
    assert list_resp.status_code == 200
    symptoms = list_resp.get_json()["symptoms"]
    assert len(symptoms) == 5
    assert len({entry["timestamp"] for entry in symptoms}) == 5


def test_get_returns_correct_patient_records_in_ascending_order(client, db_path):
    """16 & 17. GET returns records for the patient sorted oldest first, latest last."""
    conn = create_connection(db_path)
    try:
        base = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)
        # Insert out of chronological order intentionally to verify sorting.
        create_symptom_log(conn, "PAT001", "Third chronologically", 8, timestamp_override=base + timedelta(hours=3))
        create_symptom_log(conn, "PAT001", "First chronologically", 2, timestamp_override=base + timedelta(hours=1))
        create_symptom_log(conn, "PAT001", "Second chronologically", 5, timestamp_override=base + timedelta(hours=2))
    finally:
        conn.close()

    resp = client.get("/api/patients/PAT001/symptoms")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["patient_id"] == "PAT001"
    assert body["count"] == 3
    descriptions = [item["symptom_description"] for item in body["symptoms"]]
    assert descriptions == [
        "First chronologically",
        "Second chronologically",
        "Third chronologically",
    ]
    timestamps = [item["timestamp"] for item in body["symptoms"]]
    assert timestamps == sorted(timestamps)


def test_patient_records_remain_isolated(client):
    """18. Records belonging to different patients remain strictly isolated."""
    assert client.post(
        "/api/patients/PAT001/symptoms",
        json={"symptom_description": "PAT001 Headache", "severity": 6},
    ).status_code == 201
    assert client.post(
        "/api/patients/PAT002/symptoms",
        json={"symptom_description": "PAT002 Fever", "severity": 8},
    ).status_code == 201

    resp_p1 = client.get("/api/patients/PAT001/symptoms")
    resp_p2 = client.get("/api/patients/PAT002/symptoms")

    assert resp_p1.status_code == 200
    assert resp_p2.status_code == 200

    p1_items = resp_p1.get_json()["symptoms"]
    p2_items = resp_p2.get_json()["symptoms"]

    assert len(p1_items) == 1
    assert p1_items[0]["patient_id"] == "PAT001"
    assert p1_items[0]["symptom_description"] == "PAT001 Headache"

    assert len(p2_items) == 1
    assert p2_items[0]["patient_id"] == "PAT002"
    assert p2_items[0]["symptom_description"] == "PAT002 Fever"


def test_unknown_patient_returns_empty_list(client):
    """19. Querying an unknown patient returns HTTP 200 with an empty symptoms list."""
    resp = client.get("/api/patients/UNKNOWN999/symptoms")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["patient_id"] == "UNKNOWN999"
    assert body["count"] == 0
    assert body["symptoms"] == []


def test_trend_api_calculates_daily_averages_and_excludes_out_of_range(client, db_path):
    """20 & 21. Trend API groups by UTC date, averages severity accurately, and excludes out-of-range dates."""
    now_utc = datetime.now(timezone.utc)
    today_dt = now_utc.replace(hour=10, minute=0, second=0, microsecond=0)
    yesterday_dt = today_dt - timedelta(days=1)
    old_dt = today_dt - timedelta(days=35)

    conn = create_connection(db_path)
    try:
        # Yesterday: severities 4 and 7 -> avg 5.5, count 2
        create_symptom_log(conn, "PAT001", "Yesterday morning", 4, timestamp_override=yesterday_dt)
        create_symptom_log(
            conn,
            "PAT001",
            "Yesterday evening",
            7,
            timestamp_override=yesterday_dt + timedelta(hours=4),
        )
        # Today: severity 8 -> avg 8.0, count 1
        create_symptom_log(conn, "PAT001", "Today symptom", 8, timestamp_override=today_dt)
        # 35 days ago: outside default 30-day window
        create_symptom_log(conn, "PAT001", "Old symptom", 10, timestamp_override=old_dt)
    finally:
        conn.close()

    resp = client.get("/api/patients/PAT001/symptoms/trends?days=30")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["patient_id"] == "PAT001"
    assert body["days"] == 30

    trends = body["trends"]
    assert len(trends) == 2
    assert trends[0] == {
        "date": yesterday_dt.date().isoformat(),
        "average_severity": 5.5,
        "entry_count": 2,
    }
    assert trends[1] == {
        "date": today_dt.date().isoformat(),
        "average_severity": 8.0,
        "entry_count": 1,
    }

    # Verify smaller window (days=1) excludes yesterday as well.
    resp_1d = client.get("/api/patients/PAT001/symptoms/trends?days=1")
    assert resp_1d.status_code == 200
    trends_1d = resp_1d.get_json()["trends"]
    assert len(trends_1d) == 1
    assert trends_1d[0]["date"] == today_dt.date().isoformat()


@pytest.mark.parametrize("bad_days", ["0", "-5", "abc", "7.5", "", "999"])
def test_trend_api_rejects_invalid_days_parameter(client, bad_days):
    """Trend API validates the 'days' query parameter and rejects invalid values."""
    resp = client.get(f"/api/patients/PAT001/symptoms/trends?days={bad_days}")
    assert resp.status_code == 400
    assert "error" in resp.get_json()


def test_database_persistence_across_app_restart(db_path):
    """22. Records persist in SQLite after creating a fresh Flask application instance."""
    app_one = create_app({"TESTING": True, "DATABASE_PATH": db_path})
    client_one = app_one.test_client()

    post_resp = client_one.post(
        "/api/patients/PAT_PERSIST/symptoms",
        json={"symptom_description": "Persistent joint ache", "severity": 6},
    )
    assert post_resp.status_code == 201
    created_id = post_resp.get_json()["data"]["id"]

    # Simulate application restart by instantiating a new Flask app on the same SQLite path.
    app_two = create_app({"TESTING": True, "DATABASE_PATH": db_path})
    client_two = app_two.test_client()

    get_resp = client_two.get("/api/patients/PAT_PERSIST/symptoms")
    assert get_resp.status_code == 200
    symptoms = get_resp.get_json()["symptoms"]
    assert len(symptoms) == 1
    assert symptoms[0]["id"] == created_id
    assert symptoms[0]["symptom_description"] == "Persistent joint ache"
    assert symptoms[0]["severity"] == 6


def test_unexpected_server_error_does_not_leak_traceback(app, monkeypatch):
    """Server errors return HTTP 500 with a safe generic message and no traceback."""
    def boom(*_args, **_kwargs):
        raise RuntimeError("Sensitive internal DB failure detail")

    monkeypatch.setattr("backend.app.get_patient_symptoms", boom)
    app.config["PROPAGATE_EXCEPTIONS"] = False
    client = app.test_client()

    resp = client.get("/api/patients/PAT001/symptoms")
    assert resp.status_code == 500
    body = resp.get_json()
    assert body["error"] == "An unexpected internal server error occurred."
    assert "Traceback" not in json.dumps(body)
    assert "Sensitive" not in json.dumps(body)


def test_seed_script_creates_at_least_five_unique_entries_without_duplicates_or_user_deletion(db_path):
    """Controlled seed script creates >=5 unique entries, avoids duplicates, and preserves other users."""
    app_seeded = create_app({"TESTING": True, "DATABASE_PATH": db_path})
    client_seeded = app_seeded.test_client()

    # Create a separate user record before seeding.
    user_resp = client_seeded.post(
        "/api/patients/PAT_REAL_USER/symptoms",
        json={"symptom_description": "User symptom", "severity": 4},
    )
    assert user_resp.status_code == 201

    first_insert = seed_demo_data(db_path=db_path, reset=False)
    assert first_insert >= 5

    # Re-running without --reset must not insert duplicate demo rows.
    second_insert = seed_demo_data(db_path=db_path, reset=False)
    assert second_insert == 0

    # Even --reset on PAT001 must not delete PAT_REAL_USER records.
    reset_insert = seed_demo_data(db_path=db_path, reset=True)
    assert reset_insert >= 5

    resp = client_seeded.get("/api/patients/PAT001/symptoms")
    assert resp.status_code == 200
    symptoms = resp.get_json()["symptoms"]
    assert len(symptoms) >= 5
    assert len({entry["timestamp"] for entry in symptoms}) == len(symptoms)

    user_check = client_seeded.get("/api/patients/PAT_REAL_USER/symptoms")
    assert user_check.status_code == 200
    assert user_check.get_json()["count"] == 1


def test_frontend_dashboard_contains_buttons_only_and_demo_label(client):
    """Frontend HTML uses numbered 1-10 severity buttons (no duplicate dropdown) and Demo Data label."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'id="severitySelect"' not in html
    assert 'data-severity="1"' in html
    assert 'data-severity="10"' in html
    assert "Demo Data" in html
    assert "Sample Records" in html
