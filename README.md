# HealthTrack — Patient Symptom Tracker

> *"Understand your symptoms. Track your health. Stay informed."*

## 1. Project Overview

**HealthTrack** is a full-stack web application built for the AidenAI AI/ML Intern Build Round assessment. It enables patients to record their symptoms over time, assign severity ratings on a 1–10 scale, inspect their chronological symptom history, and visualize daily average severity trends across the last 30 days using an interactive dashboard.

> **Important Scope Notice:** HealthTrack is strictly a **personal symptom tracking and health communication tool**. It does **not** provide medical diagnoses, clinical assessments, prescriptions, or treatment recommendations.

---

## 2. Problem Statement

Patients managing recurring or evolving symptoms often rely on memory or scattered notes during medical appointments, making it difficult to accurately describe symptom frequency, progression, and intensity to healthcare providers. HealthTrack solves this by providing a structured, persistent, chronological log and a 30-day severity trend view backed by a relational database.

---

## 3. Features

- **Patient Record Switching:** Switch between patient profiles by Patient ID (default demo profile `PAT001` is clearly labeled as **Demo Data · Sample Records**) without authentication overhead.
- **Symptom Logging with Strict Validation:** Record a symptom description and select severity (`1–10`) via accessible numbered buttons with descriptive UI classifications (`1–3: Mild`, `4–6: Moderate`, `7–8: High`, `9–10: Severe`).
- **Automatic UTC ISO 8601 Timestamps:** Every entry receives a backend-generated UTC timestamp guaranteed to be unique per patient, even under rapid consecutive submissions.
- **Summary Metrics Dashboard:** Real-time, database-derived summary cards for total entries, average severity, highest recorded severity, and most recent symptom entry.
- **Chronological Symptom History Table:** Displays records sorted oldest-first (newest at the bottom) with severity badges, readable UTC dates/times, loading/empty states, and responsive horizontal scrolling.
- **30-Day Severity Trend Chart:** Interactive Chart.js line chart visualizing daily average severity (Y-axis `1–10`) over the last 30 UTC calendar days with tooltips showing date, average severity, and entry count.
- **Print-Friendly Summary:** Clean print stylesheet for sharing organized symptom timelines with healthcare providers.
- **Comprehensive Error Handling:** Clear UI feedback for validation errors, network failures, server errors, and invalid patient IDs.

---

## 4. Technology Stack

| Layer | Technology |
|---|---|
| **Backend** | Python 3, Flask 3.1.3, REST API |
| **Database** | SQLite (`sqlite3` standard library) |
| **Frontend** | HTML5, CSS3, Vanilla JavaScript (ES6+), Fetch API |
| **Data Visualization** | Chart.js 4.4.7 |
| **Testing** | Pytest, Flask test client |
| **Version Control** | Git / GitHub-ready structure |

---

## 5. Architecture Explanation

HealthTrack follows a clean layered architecture served from a single local Flask process:

1. **Presentation Layer (`frontend/`):** Static HTML/CSS/JS dashboard served directly by Flask at `/`. Communicates with backend REST APIs via the Fetch API and renders updates safely using `textContent` and `createElement` to prevent XSS.
2. **Routing & HTTP Layer (`backend/app.py`):** Application factory (`create_app`) defining REST endpoints, JSON parsing, error handlers (returning structured JSON without exposing internal stack traces), and serving the frontend.
3. **Service & Validation Layer (`backend/services.py`):** Input validation (`validate_patient_id`, `validate_symptom_payload`, `validate_days_param`), monotonic UTC timestamp allocation, symptom persistence, and 30-day trend aggregation.
4. **Domain Models (`backend/models.py`):** Typed dataclasses (`SymptomLog`, `DailyTrend`) and `ValidationError` domain exception.
5. **Data Access Layer (`backend/database.py`):** SQLite connection management, schema initialization (`init_db`), and request-scoped connection cleanup.

---

## 6. Project Folder Structure

```text
HealthTrack/
│
├── backend/
│   ├── __init__.py          # Exports create_app factory
│   ├── app.py               # Flask app factory, API routes, error handlers
│   ├── database.py          # SQLite connection, schema creation, teardown
│   ├── models.py            # SymptomLog, DailyTrend dataclasses & ValidationError
│   └── services.py          # Validation, unique timestamping, trend aggregation
│
├── frontend/
│   ├── index.html           # Patient dashboard markup
│   ├── style.css            # Responsive healthcare UI & print stylesheet
│   └── script.js            # Fetch API client, DOM rendering, Chart.js setup
│
├── tests/
│   ├── conftest.py          # Isolated temporary SQLite fixtures
│   └── test_api.py          # 50 automated Pytest test cases
│
├── requirements.txt         # Python dependencies
├── README.md                # Project documentation
├── .gitignore               # Git exclusions (venv, cache, *.db)
├── run.py                   # Local application entry point
└── seed.py                  # Controlled demo data seeding script
```

---

## 7. Database Schema

The SQLite database is automatically initialized at runtime (`healthtrack.db` by default, configurable via `HEALTHTRACK_DB_PATH`).

Table: **`symptom_logs`**

| Column | Type | Constraints |
|---|---|---|
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` |
| `patient_id` | `TEXT` | `NOT NULL`, `CHECK (length(trim(patient_id)) > 0)` |
| `symptom_description` | `TEXT` | `NOT NULL`, `CHECK (length(trim(symptom_description)) > 0)` |
| `severity` | `INTEGER` | `NOT NULL`, `CHECK (severity >= 1 AND severity <= 10)` |
| `timestamp` | `TEXT` | `NOT NULL`, `CHECK (length(trim(timestamp)) > 0)` |

Additional constraints and indexes:
- `UNIQUE (patient_id, timestamp)` — Guarantees every symptom entry for a patient has a unique UTC ISO 8601 timestamp.
- `idx_symptom_logs_patient_timestamp` on `(patient_id, timestamp, id)` — Optimizes chronological per-patient retrieval and deterministic sorting.

---

## 8. API Endpoint Documentation

### Health Check
- **GET** `/api/health`
- Returns `200 OK` when the server is running.

### API 1: Create a Symptom Entry
- **Method:** `POST`
- **Endpoint:** `/api/patients/<patient_id>/symptoms`
- **Validation Rules:**
  - `patient_id`: 1–64 characters matching `^[A-Za-z0-9_-]+$`.
  - `symptom_description`: Required non-empty string (1–500 characters after trimming).
  - `severity`: Required integer strictly between `1` and `10` (rejects floats, booleans, strings, `0`, `11`, missing values).
  - Rejects invalid JSON, non-object JSON, and unexpected fields with `400 Bad Request`.

**Request Example:**
```json
{
  "symptom_description": "Headache",
  "severity": 7
}
```

**Success Response (`201 Created`):**
```json
{
  "message": "Symptom logged successfully",
  "data": {
    "id": 1,
    "patient_id": "PAT001",
    "symptom_description": "Headache",
    "severity": 7,
    "timestamp": "2026-12-10T10:30:00.123456+00:00"
  }
}
```

**Validation Error Response (`400 Bad Request`):**
```json
{
  "error": "severity must be an integer between 1 and 10."
}
```

### API 2: Retrieve Patient Symptoms
- **Method:** `GET`
- **Endpoint:** `/api/patients/<patient_id>/symptoms`
- Returns all records strictly isolated to `patient_id`, sorted in ascending `timestamp` order with a deterministic secondary sort on `id` (`ORDER BY timestamp ASC, id ASC`). Returns an empty list if the patient has no records.

**Success Response (`200 OK`):**
```json
{
  "patient_id": "PAT001",
  "count": 1,
  "symptoms": [
    {
      "id": 1,
      "patient_id": "PAT001",
      "symptom_description": "Headache",
      "severity": 7,
      "timestamp": "2026-12-10T10:30:00.123456+00:00"
    }
  ]
}
```

### API 3: Retrieve Symptom Severity Trends
- **Method:** `GET`
- **Endpoint:** `/api/patients/<patient_id>/symptoms/trends?days=30`
- **Query Parameters:** `days` (optional integer between `1` and `365`; defaults to `30`).
- Groups entries within the trailing `days` UTC calendar window by date (`YYYY-MM-DD`) and computes the daily `average_severity` and `entry_count`.

**Success Response (`200 OK`):**
```json
{
  "patient_id": "PAT001",
  "days": 30,
  "trends": [
    {
      "date": "2026-12-01",
      "average_severity": 5.5,
      "entry_count": 2
    },
    {
      "date": "2026-12-02",
      "average_severity": 7.0,
      "entry_count": 1
    }
  ]
}
```

---

## 9. Installation & Setup

### Prerequisites
- Python 3.10+ (verified on Python 3.14.6)

### 1. Clone the Repository
```bash
git clone <your-repository-url>
cd HealthTrack
```

### 2. Create and Activate a Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

---

## 10. Running the Application

Start the Flask development server:
```bash
python run.py
```

Open your browser and navigate to:
```text
http://127.0.0.1:5000
```

Optional environment variables:
- `HEALTHTRACK_HOST` (default: `127.0.0.1`)
- `HEALTHTRACK_PORT` (default: `5000`)
- `HEALTHTRACK_DB_PATH` (default: `./healthtrack.db`)
- `HEALTHTRACK_DEBUG` (default: `false`)

---

## 11. Sample Patient Data Instructions

To populate realistic sample records for demo patient `PAT001` (7 entries across the past 12 days with unique UTC timestamps) without committing database files to Git:

```bash
python seed.py
```

If `PAT001` already has 5 or more records, `seed.py` exits without inserting duplicate demo entries.

To clear only `PAT001` demo records and re-seed fresh sample data (without deleting or modifying records belonging to any other patient ID):

```bash
python seed.py --reset
```

---

## 12. Running Automated Tests

Tests use Pytest and isolated temporary SQLite databases via `tmp_path` so production/local databases are never modified.

```bash
pytest -v
```

*(If running inside the virtual environment directly on Windows without activating: `.\venv\Scripts\pytest.exe -v`)*

Latest test run result: **50 passed, 0 failed, in 1.75 seconds**.

---

## 13. Technical Decisions & Trade-Offs

- **SQLite with Parameterized Queries:** Chosen over an ORM (like SQLAlchemy) to keep dependencies minimal while maintaining explicit control over `CHECK` constraints, `UNIQUE (patient_id, timestamp)`, and indexes. Trade-off: schema migrations must be managed manually if columns evolve.
- **Monotonic Timestamp Allocation:** Rapid consecutive submissions on the same machine can share the same clock microsecond. Before inserting, the service checks the patient's latest timestamp and increments by 1 microsecond when needed, backed by a retry loop on `UNIQUE` constraint collisions.
- **Sparse Trend Series on the Backend:** `/trends` returns only UTC dates that contain recorded symptoms (matching the specification's response structure) rather than padding 30 empty zero/null rows. This keeps responses compact and lets the frontend render an explicit empty state when no logs exist.
- **Flask Serving Static Frontend:** Eliminates CORS configuration issues and ensures one command starts both the API and UI.

---

## 14. Known Limitations

- **No Authentication / Authorization:** Per assessment requirements, any user can enter and view any Patient ID. Not suitable for multi-tenant production deployment without adding authentication and access control.
- **Chart.js CDN Dependency:** The 30-day trend chart loads Chart.js from `cdn.jsdelivr.net`; in an offline environment without internet access, the dashboard displays an error notice in the chart panel while the rest of the application continues to function.
- **Single-Node SQLite Concurrency:** Suitable for local and low-concurrency workloads; high-concurrency production traffic would benefit from PostgreSQL.

---

## 15. Future Improvements

- Add pagination or date-range filtering for patients with hundreds of symptom entries.
- Add CSV/PDF export for sharing structured symptom reports with clinicians.
- Bundle Chart.js locally to eliminate external CDN reliance for offline usage.
- Add symptom category tags and optional medication/trigger notes.
- Introduce user authentication and role-based access control for clinical deployments.

---

## 16. AI Usage Disclosure

- **AI Tools Used:** Google Antigravity was used as the interactive engineering assistant during implementation, test creation, and documentation.
- **AI-Assisted Parts:** Project scaffolding, SQLite schema and service functions, Flask REST endpoints, responsive HTML/CSS/JS dashboard, Chart.js integration, Pytest suite, and initial README drafting.
- **Review & Modifications Made:**
  - Verified Python `bool` vs `int` type-checking (`isinstance(val, bool)` checked prior to `isinstance(val, int)`) because `bool` subclasses `int` in Python.
  - Added `sys.path` resolution in `tests/conftest.py` after running `pytest -v` exposed a `ModuleNotFoundError` when invoking the `pytest` executable directly on Windows without `python -m pytest`.
  - Reviewed SQL queries to confirm 100% parameterization, strict per-patient isolation, and deterministic sorting (`ORDER BY timestamp ASC, id ASC`).
  - Removed the duplicate severity `<select>` dropdown in favor of an accessible `role="radiogroup"` of numbered `1–10` buttons with arrow-key support, and added a `Demo Data · Sample Records` badge for `PAT001`.
- **Verification Performed:** Executed the automated Pytest suite (`pytest -v`: **50 passed, 0 failed, in 1.75 seconds**), reviewed the SQL queries, validation logic, and frontend integration, and ran the application locally with `PAT001` demo records seeded via `seed.py`.
