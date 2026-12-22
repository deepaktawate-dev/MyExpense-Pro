
from datetime import date

from flask import (
    render_template,
    redirect,
    url_for,
    flash,
    abort,
    request
)

from flask_login import login_required, current_user
from sqlalchemy import select, or_
from wtforms.fields import SelectChoice

from app.extensions import db
from app.models import Transaction
from app.forms import TransactionForm

from . import bp


# ==========================================
# CATEGORY RULES
# ==========================================

CATEGORY_RULES = {

    "income": [
        "Salary",
        "Business",
        "Investment",
        "Other"
    ],

    "expense": [
        "Food",
        "Shopping",
        "Travel",
        "Bills",
        "Health",
        "Entertainment",
        "Education",
        "Other"
    ]

}


def configure_category_choices(form):
    """
    Configure allowed categories according to
    the selected transaction type.

    WTForms will reject categories that are not
    included in the selected transaction type.
    """

    transaction_type = form.transaction_type.data

    allowed_categories = CATEGORY_RULES.get(
        transaction_type,
        []
    )

    form.category.choices = [
        SelectChoice(category, category)
        for category in allowed_categories
    ]


# ==========================================
# TRANSACTION LIST
# ==========================================

@bp.route("/")
@login_required
def index():

    # -------------------------
    # 1. Read filter parameters
    # -------------------------

    search_query = (
        request.args.get("q", "", type=str).strip()[:100]
    )

    type_filter = request.args.get(
        "type", "", type=str
    )

    category_filter = request.args.get(
        "category", "", type=str
    )

    raw_start = request.args.get("start_date")
    raw_end = request.args.get("end_date")

    try:

        start_date = (
            date.fromisoformat(raw_start)
            if raw_start else None
        )

        end_date = (
            date.fromisoformat(raw_end)
            if raw_end else None
        )

    except ValueError:

        abort(400, description="Invalid date format.")

    # -------------------------
    # 2. Validate filters
    # -------------------------

    if type_filter not in ("", "income", "expense"):
        abort(400, description="Invalid transaction type.")

    if category_filter and len(category_filter) > 50:
        abort(400, description="Invalid category.")

    if start_date and end_date and end_date < start_date:
        abort(400, description="End date cannot be before start date.")

    # -------------------------
    # 3. Build secure query
    # -------------------------

    stmt = select(Transaction).where(
        Transaction.user_id == current_user.id
    )

    if search_query:

        stmt = stmt.where(
            or_(
                Transaction.category.ilike(
                    f"%{search_query}%"
                ),
                Transaction.description.ilike(
                    f"%{search_query}%"
                )
            )
        )

    if type_filter:

        stmt = stmt.where(
            Transaction.transaction_type == type_filter
        )

    if category_filter:

        stmt = stmt.where(
            Transaction.category == category_filter
        )

    if start_date:

        stmt = stmt.where(
            Transaction.transaction_date >= start_date
        )

    if end_date:

        stmt = stmt.where(
            Transaction.transaction_date <= end_date
        )

    stmt = stmt.order_by(
        Transaction.transaction_date.desc(),
        Transaction.id.desc()
    )

    # -------------------------
    # 4. Pagination
    # -------------------------

    page = request.args.get("page", 1, type=int)

    pagination = db.paginate(
        stmt,
        page=page,
        per_page=10,
        error_out=False
    )

    # -------------------------
    # 5. Available categories
    # -------------------------

    categories = db.session.scalars(
        select(Transaction.category)
        .where(
            Transaction.user_id == current_user.id
        )
        .distinct()
        .order_by(Transaction.category)
    ).all()

    return render_template(
        "transactions/index.html",
        transactions=pagination.items,
        pagination=pagination,
        categories=categories,
        search_query=search_query,
        type_filter=type_filter,
        category_filter=category_filter,
        start_date=start_date,
        end_date=end_date
    )


# ==========================================
# ADD TRANSACTION
# ==========================================

@bp.route("/add", methods=["GET", "POST"])
@login_required
def add():

    form = TransactionForm()

    # Configure categories before validation.
    configure_category_choices(form)

    if form.validate_on_submit():

        transaction = Transaction(
            user_id=current_user.id,
            transaction_type=form.transaction_type.data,
            amount=form.amount.data,
            category=form.category.data,
            transaction_date=form.transaction_date.data,
            description=(
                form.description.data.strip()
                if form.description.data else None
            )
        )

        db.session.add(transaction)
        db.session.commit()

        flash(
            "Transaction added successfully.",
            "success"
        )

        return redirect(url_for("transactions.index"))

    return render_template(
        "transactions/form.html",
        form=form,
        page_title="Add Transaction"
    )


# ==========================================
# EDIT TRANSACTION
# ==========================================

@bp.route("/<int:transaction_id>/edit", methods=["GET", "POST"])
@login_required
def edit(transaction_id):

    transaction = db.session.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id
        )
    )

    if transaction is None:
        abort(404)

    form = TransactionForm(obj=transaction)

    # Configure categories according to the
    # existing or newly selected transaction type.
    configure_category_choices(form)

    if form.validate_on_submit():

        transaction.transaction_type = form.transaction_type.data
        transaction.amount = form.amount.data
        transaction.category = form.category.data
        transaction.transaction_date = form.transaction_date.data

        transaction.description = (
            form.description.data.strip()
            if form.description.data else None
        )

        db.session.commit()

        flash(
            "Transaction updated successfully.",
            "success"
        )

        return redirect(url_for("transactions.index"))

    return render_template(
        "transactions/form.html",
        form=form,
        page_title="Edit Transaction"
    )


# ==========================================
# DELETE TRANSACTION
# ==========================================

@bp.route("/<int:transaction_id>/delete", methods=["POST"])
@login_required
def delete(transaction_id):

    transaction = db.session.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id,
            Transaction.user_id == current_user.id
        )
    )

    if transaction is None:
        abort(404)

    db.session.delete(transaction)
    db.session.commit()

    flash(
        "Transaction deleted successfully.",
        "success"
    )

    return redirect(url_for("transactions.index"))
