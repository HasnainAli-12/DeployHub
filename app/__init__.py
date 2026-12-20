import os

from flask import Flask
from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect

from .ratelimit import RateLimiter

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "main.login"
csrf = CSRFProtect()


def _env_flag(name, default):
    """Read a true/false value from an environment variable."""
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def create_app(test_config=None):
    app = Flask(__name__)
    data_dir = os.environ.get("DATA_DIR", "instance")
    os.makedirs(data_dir, exist_ok=True)

    testing = bool(test_config and test_config.get("TESTING"))
    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if not secret_key:
        if testing:
            secret_key = "test-only-secret-key"
        else:
            raise RuntimeError(
                "SECRET_KEY is not set. Set the SECRET_KEY environment variable before you start the app."
            )

    app.config["SECRET_KEY"] = secret_key
    app.config["SESSION_COOKIE_SECURE"] = _env_flag("SESSION_COOKIE_SECURE", True)
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SQLALCHEMY_DATABASE_URI"] = (
        f"sqlite:///{os.path.abspath(data_dir)}/deployhub.db"
    )
    app.config["AUTH_RATE_LIMIT_MAX"] = 5
    app.config["AUTH_RATE_LIMIT_WINDOW"] = 60
    if test_config:
        app.config.update(test_config)

    app.extensions["auth_limiter"] = RateLimiter(
        app.config["AUTH_RATE_LIMIT_MAX"], app.config["AUTH_RATE_LIMIT_WINDOW"]
    )
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .migrations import (
        migrate_deployment_name_unique,
        migrate_deployment_stage,
)
    from .routes import main

    app.register_blueprint(main)

    with app.app_context():
        db.create_all()
        migrate_deployment_name_unique()
        migrate_deployment_stage()
    return app
