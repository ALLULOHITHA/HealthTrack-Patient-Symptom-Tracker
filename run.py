"""Application entry point for running the HealthTrack server locally."""

import os

from backend import create_app

app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HEALTHTRACK_HOST", "127.0.0.1")
    port = int(os.environ.get("HEALTHTRACK_PORT", "5000"))
    debug = os.environ.get("HEALTHTRACK_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug)
