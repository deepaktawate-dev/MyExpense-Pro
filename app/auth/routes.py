
from urllib.parse import urljoin, urlparse

from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    request
)

from flask_login import (
    login_user,
    logout_user,
    current_user,
    login_required
)

from sqlalchemy.exc import IntegrityError

from . import bp

from ..extensions import db, limiter
from ..models import User
from ..forms import RegistrationForm, LoginForm


def is_safe_next_url(target):

    if not target:
        return False

    reference_url = urlparse(request.host_url)

    target_url = urlparse(
        urljoin(request.host_url, target)
    )

    return (
        target_url.scheme == reference_url.scheme
        and target_url.netloc == reference_url.netloc
    )


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit(
    "3 per hour",
    methods=["POST"],
    error_message="Too many registration attempts. Please try again later."
)
def register():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = RegistrationForm()

    if form.validate_on_submit():

        email = form.email.data.strip().lower()

        existing_user = db.session.scalar(
            db.select(User).where(User.email == email)
        )

        if existing_user:

            flash(
                "An account with this email already exists.",
                "danger"
            )

            return render_template(
                "auth/register.html",
                form=form
            )

        user = User(
            display_name=form.display_name.data.strip(),
            email=email
        )

        user.set_password(form.password.data)

        try:

            db.session.add(user)
            db.session.commit()

        except IntegrityError:

            db.session.rollback()

            flash(
                "This email is already registered.",
                "danger"
            )

            return render_template(
                "auth/register.html",
                form=form
            )

        login_user(user)

        flash(
            "Your account has been created successfully!",
            "success"
        )

        return redirect(url_for("dashboard.index"))

    return render_template(
        "auth/register.html",
        form=form
    )


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit(
    "5 per minute; 30 per hour",
    methods=["POST"],
    error_message="Too many login attempts. Please try again later."
)
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    form = LoginForm()

    if form.validate_on_submit():

        email = form.email.data.strip().lower()

        user = db.session.scalar(
            db.select(User).where(User.email == email)
        )

        if user and user.check_password(form.password.data):

            login_user(
                user,
                remember=form.remember_me.data
            )

            flash(
                f"Welcome back, {user.display_name}!",
                "success"
            )

            next_page = request.args.get("next")

            if is_safe_next_url(next_page):
                return redirect(next_page)

            return redirect(url_for("dashboard.index"))

        flash(
            "Invalid email or password.",
            "danger"
        )

    return render_template(
        "auth/login.html",
        form=form
    )


@bp.post("/logout")
@login_required
def logout():

    logout_user()

    flash(
        "You have been logged out successfully.",
        "success"
    )

    return redirect(url_for("auth.login"))
