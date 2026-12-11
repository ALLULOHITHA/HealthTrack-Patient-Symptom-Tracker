"""Controlled seed script to populate sample patient symptom entries in SQLite."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
from typing import List, Tuple

from backend.database import create_connection, get_db_path, init_db
from backend.services import create_symptom_log, get_patient_symptoms

DEFAULT_DEMO_PATIENT = "PAT001"


def build_sample_entries(now_utc: datetime) -> List[Tuple[str, int, datetime]]:
    """Build realistic sample symptom entries across recent days for demonstration."""
    return [
        ("Mild morning fatigue and dry eyes", 3, now_utc - timedelta(days=12, hours=4)),
        ("Tension headache after screen work", 6, now_utc - timedelta(days=9, hours=2)),
        ("Tension headache and neck stiffness", 7, now_utc - timedelta(days=9, hours=1)),
        ("Lower back soreness in evening", 4, now_utc - timedelta(days=6, hours=5)),
        ("Seasonal nasal congestion", 5, now_utc - timedelta(days=3, hours=3)),
        ("Persistent migraine with light sensitivity", 8, now_utc - timedelta(days=1, hours=6)),
        ("Slight residual headache, improving", 2, now_utc - timedelta(hours=3)),
    ]


def seed_demo_data(db_path: str | None = None, reset: bool = False) -> int:
    """Insert demo symptom logs for PAT001 and return the number of inserted rows."""
    resolved_path = get_db_path(db_path)
    init_db(resolved_path)

    conn = create_connection(resolved_path)
    try:
        if reset:
            conn.execute(
                "DELETE FROM symptom_logs WHERE patient_id = ?",
                (DEFAULT_DEMO_PATIENT,),
            )
            conn.commit()
        else:
            existing = get_patient_symptoms(conn, DEFAULT_DEMO_PATIENT)
            if len(existing) >= 5:
                print(
                    f"Patient {DEFAULT_DEMO_PATIENT} already has {len(existing)} records. "
                    "Use --reset to replace demo data."
                )
                return 0

        now_utc = datetime.now(timezone.utc)
        entries = build_sample_entries(now_utc)
        inserted = 0
        for description, severity, ts in entries:
            create_symptom_log(
                conn,
                DEFAULT_DEMO_PATIENT,
                description,
                severity,
                timestamp_override=ts,
            )
            inserted += 1

        print(
            f"Inserted {inserted} Demo Data / Sample Records for {DEFAULT_DEMO_PATIENT} "
            f"into {resolved_path}."
        )
        return inserted
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed sample HealthTrack patient data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Clear existing PAT001 records before inserting sample entries.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional SQLite database path override.",
    )
    args = parser.parse_args()
    seed_demo_data(db_path=args.db_path, reset=args.reset)
