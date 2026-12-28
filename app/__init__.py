"""Flask application factory.

WP-1 creates the skeleton. WP-8 registers the routes.

The presentation layer reads the database and renders HTML and SVG.
It must never call a federal API during a page request (Spec section 4.1).
"""

from __future__ import annotations

from flask import Flask

from ingest.common import get_config


def create_app() -> Flask:
    """Build and configure the Flask application."""
    app = Flask(__name__)

    # Fails immediately with a clear message when an environment value is
    # missing, rather than part-way through a request (WP-1 acceptance criteria).
    config = get_config()
    app.config["APP_CONFIG"] = config

    from app import security
    from app.routes import bp

    app.register_blueprint(bp)
    security.register(app)

    return app
