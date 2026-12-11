"""Business logic, input validation, and database service functions for HealthTrack."""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.models import DailyTrend, SymptomLog, ValidationError

PATIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_DESCRIPTION_LENGTH = 500
DEFAULT_TREND_DAYS = 30
MAX_TREND_DAYS = 365
ALLOWED_SYMPTOM_FIELDS = {"symptom_description", "severity"}


def validate_patient_id(patient_id: Any) -> str:
    """Validate that patient_id is a non-empty identifier using safe characters."""
    if not isinstance(patient_id, str) or not patient_id:
        raise ValidationError("Patient ID is required.")
    if not PATIENT_ID_PATTERN.fullmatch(patient_id):
        raise ValidationError(
            "Invalid patient ID. Use 1 to 64 characters containing only letters, numbers, hyphens, or underscores."
        )
    return patient_id


def validate_symptom_payload(payload: Any) -> Tuple[str, int]:
    """Validate incoming symptom creation payload and return cleaned (description, severity)."""
    if not isinstance(payload, dict):
        raise ValidationError("Request payload must be a JSON object.")

    unexpected_fields = set(payload.keys()) - ALLOWED_SYMPTOM_FIELDS
    if unexpected_fields:
        joined = ", ".join(sorted(unexpected_fields))
        raise ValidationError(f"Unexpected field(s) in request body: {joined}.")

    if "symptom_description" not in payload or payload["symptom_description"] is None:
        raise ValidationError("symptom_description is required.")

    raw_description = payload["symptom_description"]
    if not isinstance(raw_description, str):
        raise ValidationError("symptom_description must be a string.")

    cleaned_description = raw_description.strip()
    if not cleaned_description:
        raise ValidationError("symptom_description must not be empty or whitespace only.")
    if len(cleaned_description) > MAX_DESCRIPTION_LENGTH:
        raise ValidationError(
            f"symptom_description must not exceed {MAX_DESCRIPTION_LENGTH} characters."
        )

    if "severity" not in payload or payload["severity"] is None:
        raise ValidationError("severity is required.")

    raw_severity = payload["severity"]
    # Check bool before int because bool is a subclass of int in Python.
    if isinstance(raw_severity, bool) or not isinstance(raw_severity, int):
        raise ValidationError("severity must be an integer between 1 and 10.")
    if raw_severity < 1 or raw_severity > 10:
        raise ValidationError("severity must be an integer between 1 and 10 inclusive.")

    return cleaned_description, raw_severity


def validate_days_param(raw_days: Optional[str]) -> int:
    """Validate the optional 'days' query parameter for trend aggregation."""
    if raw_days is None:
        return DEFAULT_TREND_DAYS

    cleaned = raw_days.strip()
    if not cleaned or not cleaned.isdigit():
        raise ValidationError(
            f"days must be a positive integer between 1 and {MAX_TREND_DAYS}."
        )

    days = int(cleaned)
    if days < 1 or days > MAX_TREND_DAYS:
        raise ValidationError(
            f"days must be a positive integer between 1 and {MAX_TREND_DAYS}."
        )
    return days


def _next_unique_utc_timestamp(
    conn: sqlite3.Connection,
    patient_id: str,
    base_dt: datetime,
) -> datetime:
    """Ensure the candidate UTC timestamp is strictly greater than any existing timestamp for the patient."""
    row = conn.execute(
        """
        SELECT timestamp
        FROM symptom_logs
        WHERE patient_id = ?
        ORDER BY timestamp DESC
        LIMIT 1
        """,
        (patient_id,),
    ).fetchone()

    candidate = base_dt.astimezone(timezone.utc)
    if row is not None:
        latest_dt = datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc)
        if candidate <= latest_dt:
            candidate = latest_dt + timedelta(microseconds=1)
    return candidate


def create_symptom_log(
    conn: sqlite3.Connection,
    patient_id: str,
    symptom_description: str,
    severity: int,
    timestamp_override: Optional[datetime] = None,
) -> SymptomLog:
    """Persist a validated symptom log with a unique UTC ISO 8601 timestamp."""
    base_dt = (timestamp_override or datetime.now(timezone.utc)).astimezone(timezone.utc)

    if timestamp_override is None:
        candidate_dt = _next_unique_utc_timestamp(conn, patient_id, base_dt)
    else:
        candidate_dt = base_dt

    for _attempt in range(10):
        timestamp_iso = candidate_dt.isoformat(timespec="microseconds")
        try:
            cursor = conn.execute(
                """
                INSERT INTO symptom_logs (patient_id, symptom_description, severity, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (patient_id, symptom_description, severity, timestamp_iso),
            )
            conn.commit()
            row = conn.execute(
                """
                SELECT id, patient_id, symptom_description, severity, timestamp
                FROM symptom_logs
                WHERE id = ?
                """,
                (cursor.lastrowid,),
            ).fetchone()
            if row is None:
                raise RuntimeError("Inserted symptom log could not be retrieved.")
            return SymptomLog.from_row(row)
        except sqlite3.IntegrityError as exc:
            conn.rollback()
            if "UNIQUE constraint failed" in str(exc):
                candidate_dt = candidate_dt + timedelta(microseconds=1)
                continue
            raise

    raise RuntimeError("Unable to allocate a unique timestamp for symptom entry.")


def get_patient_symptoms(conn: sqlite3.Connection, patient_id: str) -> List[SymptomLog]:
    """Retrieve all symptom entries for a patient sorted chronologically (oldest first)."""
    rows = conn.execute(
        """
        SELECT id, patient_id, symptom_description, severity, timestamp
        FROM symptom_logs
        WHERE patient_id = ?
        ORDER BY timestamp ASC, id ASC
        """,
        (patient_id,),
    ).fetchall()
    return [SymptomLog.from_row(row) for row in rows]


def get_patient_trends(
    conn: sqlite3.Connection,
    patient_id: str,
    days: int = DEFAULT_TREND_DAYS,
    reference_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Aggregate average daily symptom severity for a patient over the requested UTC day window."""
    now_utc = (reference_now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    end_date = now_utc.date()
    start_date = end_date - timedelta(days=days - 1)
    # Coarse UTC ISO lower bound allows SQLite to leverage the (patient_id, timestamp, id) index.
    sql_lower_bound = datetime.combine(
        start_date - timedelta(days=1),
        datetime.min.time(),
        tzinfo=timezone.utc,
    ).isoformat(timespec="microseconds")

    rows = conn.execute(
        """
        SELECT severity, timestamp
        FROM symptom_logs
        WHERE patient_id = ? AND timestamp >= ?
        ORDER BY timestamp ASC, id ASC
        """,
        (patient_id, sql_lower_bound),
    ).fetchall()

    grouped_scores: Dict[str, List[int]] = defaultdict(list)
    for row in rows:
        record_dt = datetime.fromisoformat(row["timestamp"]).astimezone(timezone.utc)
        record_date = record_dt.date()
        if start_date <= record_date <= end_date:
            grouped_scores[record_date.isoformat()].append(int(row["severity"]))

    trends: List[DailyTrend] = []
    for date_key in sorted(grouped_scores.keys()):
        scores = grouped_scores[date_key]
        average = round(sum(scores) / len(scores), 2)
        trends.append(
            DailyTrend(
                date=date_key,
                average_severity=average,
                entry_count=len(scores),
            )
        )

    return {
        "patient_id": patient_id,
        "days": days,
        "trends": [trend.to_dict() for trend in trends],
    }
