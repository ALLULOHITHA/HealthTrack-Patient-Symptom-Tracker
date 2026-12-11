"""Data models and domain exceptions for HealthTrack."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from typing import Any, Dict


class ValidationError(ValueError):
    """Raised when client input fails domain or schema validation."""


@dataclass(frozen=True)
class SymptomLog:
    """Represents a single persisted patient symptom entry."""

    id: int
    patient_id: str
    symptom_description: str
    severity: int
    timestamp: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "SymptomLog":
        """Construct a SymptomLog instance from an SQLite row."""
        return cls(
            id=int(row["id"]),
            patient_id=str(row["patient_id"]),
            symptom_description=str(row["symptom_description"]),
            severity=int(row["severity"]),
            timestamp=str(row["timestamp"]),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the symptom log to a JSON-compatible dictionary."""
        return asdict(self)


@dataclass(frozen=True)
class DailyTrend:
    """Represents aggregated daily severity metrics for a single UTC date."""

    date: str
    average_severity: float
    entry_count: int

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the daily trend record to a JSON-compatible dictionary."""
        return asdict(self)
