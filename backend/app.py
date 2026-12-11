"""Flask application factory and REST API routes for HealthTrack."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, jsonify, request, send_from_directory

from backend.database import close_db, get_db, get_db_path, init_db
from backend.models import ValidationError
from backend.services import (
    create_symptom_log,
    get_patient_symptoms,
    get_patient_trends,
    validate_days_param,
    validate_patient_id,
    validate_symptom_payload,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the HealthTrack Flask application."""
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )

    app.config["DATABASE_PATH"] = get_db_path()
    app.config["TESTING"] = False
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE_PATH"])
    app.teardown_appcontext(close_db)

    @app.route("/", methods=["GET"])
    def serve_dashboard():
        """Serve the HealthTrack frontend dashboard."""
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/api/health", methods=["GET"])
    def health_check():
        """Simple health check endpoint verifying the service is running."""
        return jsonify({"status": "ok", "service": "HealthTrack"}), 200

    @app.route("/api/patients//symptoms", merge_slashes=False, methods=["GET", "POST"])
    @app.route("/api/patients/symptoms", methods=["GET", "POST"])
    @app.route("/api/patients//symptoms/trends", merge_slashes=False, methods=["GET"])
    @app.route("/api/patients/symptoms/trends", methods=["GET"])
    def missing_patient_id():
        """Reject requests missing the patient_id path parameter with HTTP 400."""
        raise ValidationError("Patient ID is required.")

    @app.route("/api/patients/<patient_id>/symptoms", methods=["POST"])
    def post_patient_symptom(patient_id: str):
        """Create a new symptom log entry for the specified patient."""
        valid_patient_id = validate_patient_id(patient_id)

        payload = request.get_json(force=True, silent=True)
        if payload is None:
            raise ValidationError("Request body must contain valid JSON.")

        description, severity = validate_symptom_payload(payload)
        created = create_symptom_log(
            get_db(),
            valid_patient_id,
            description,
            severity,
        )
        return (
            jsonify(
                {
                    "message": "Symptom logged successfully",
                    "data": created.to_dict(),
                }
            ),
            201,
        )

    @app.route("/api/patients/<patient_id>/symptoms", methods=["GET"])
    def list_patient_symptoms(patient_id: str):
        """Retrieve all symptom log entries for a patient in ascending chronological order."""
        valid_patient_id = validate_patient_id(patient_id)
        logs = get_patient_symptoms(get_db(), valid_patient_id)
        return (
            jsonify(
                {
                    "patient_id": valid_patient_id,
                    "count": len(logs),
                    "symptoms": [log.to_dict() for log in logs],
                }
            ),
            200,
        )

    @app.route("/api/patients/<patient_id>/symptoms/trends", methods=["GET"])
    def get_symptom_trends(patient_id: str):
        """Retrieve daily average symptom severity trends for a patient."""
        valid_patient_id = validate_patient_id(patient_id)
        days = validate_days_param(request.args.get("days"))
        trend_summary = get_patient_trends(get_db(), valid_patient_id, days=days)
        return jsonify(trend_summary), 200

    @app.errorhandler(ValidationError)
    def handle_validation_error(error: ValidationError):
        return jsonify({"error": str(error)}), 400

    @app.errorhandler(400)
    def handle_bad_request(_error):
        return jsonify({"error": "Invalid request."}), 400

    @app.errorhandler(404)
    def handle_not_found(_error):
        if request.path.startswith("/api/"):
            if "/api/patients//symptoms" in request.path or request.path.rstrip("/") == "/api/patients":
                return jsonify({"error": "Patient ID is required."}), 400
            return jsonify({"error": "Requested API endpoint was not found."}), 404
        return jsonify({"error": "Resource not found."}), 404

    @app.errorhandler(405)
    def handle_method_not_allowed(_error):
        return jsonify({"error": "HTTP method not allowed for this endpoint."}), 405

    @app.errorhandler(413)
    def handle_payload_too_large(_error):
        return jsonify({"error": "Request payload exceeds the 64 KB limit."}), 413

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("Unhandled server error: %s", error)
        return jsonify({"error": "An unexpected internal server error occurred."}), 500

    return app
