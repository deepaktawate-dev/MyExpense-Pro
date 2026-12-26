import os

from flask import (
    Flask,
    jsonify,
    redirect,
    request,
    url_for
)

from flask_login import current_user

from config import Config

from .extensions import (
    db,
    migrate,
    login_manager,
    csrf,
    limiter
)


def create_app(config_class=Config):

    app = Flask(
        __name__,
        instance_relative_config=True
    )

    # Load application configuration.
    app.config.from_object(config_class)

    # --------------------------------
    # Validate configuration
    # --------------------------------

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is missing. Configure your .env file."
        )

    if app.config["APP_ENV"] not in (
        "development",
        "testing",
        "production"
    ):
        raise RuntimeError(
            "APP_ENV must be development, testing or production."
        )

    # Production safety checks.
    if app.config["APP_ENV"] == "production":

        if not app.config.get("DATABASE_URL"):
            raise RuntimeError(
                "DATABASE_URL is required in production."
            )

        if not app.config.get("SESSION_COOKIE_SECURE"):
            raise RuntimeError(
                "SESSION_COOKIE_SECURE must be true in production."
            )

    # Create the instance directory.
    os.makedirs(
        app.instance_path,
        exist_ok=True
    )

    # --------------------------------
    # Initialize extensions
    # --------------------------------

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # --------------------------------
    # Flask-Login configuration
    # --------------------------------

    login_manager.login_view = "auth.login"

    login_manager.login_message = (
        "Please log in to continue."
    )

    login_manager.login_message_category = "info"

    login_manager.session_protection = (
        app.config["SESSION_PROTECTION"]
    )

    # --------------------------------
    # Load user from database
    # --------------------------------

    from .models import User
    from .constants import category_icon

    # --------------------------------
    # Template helpers
    # --------------------------------

    @app.context_processor
    def inject_template_helpers():
        return dict(category_icon=category_icon)

    @login_manager.user_loader
    def load_user(user_id):

        try:
            return db.session.get(
                User,
                int(user_id)
            )

        except (TypeError, ValueError):
            return None

    # --------------------------------
    # Register blueprints
    # --------------------------------

    from .auth import bp as auth_bp
    from .dashboard import bp as dashboard_bp
    from .transactions import bp as transactions_bp
    from .budgets import bp as budgets_bp
    from .reports import bp as reports_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(budgets_bp)
    app.register_blueprint(reports_bp)

    # --------------------------------
    # Security response headers
    # --------------------------------

    @app.after_request
    def add_security_headers(response):

        response.headers.setdefault(
            "X-Content-Type-Options",
            "nosniff"
        )

        response.headers.setdefault(
            "X-Frame-Options",
            "DENY"
        )

        response.headers.setdefault(
            "Referrer-Policy",
            "strict-origin-when-cross-origin"
        )

        response.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()"
        )

        # Enable HSTS only in production over HTTPS.
        if (
            app.config["APP_ENV"] == "production"
            and request.is_secure
        ):
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=31536000"
            )

        return response

    # --------------------------------
    # Health check
    # --------------------------------

    @app.get("/health")
    def health_check():

        return jsonify({
            "application": "MyExpense Pro",
            "status": "ok"
        })

    # --------------------------------
    # Homepage
    # --------------------------------

    @app.get("/")
    def home():

        if current_user.is_authenticated:
            return redirect(
                url_for("dashboard.index")
            )

        return redirect(
            url_for("auth.login")
        )

    return app