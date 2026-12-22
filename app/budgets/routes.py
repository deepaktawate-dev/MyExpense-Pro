from datetime import date
from calendar import month_name
from decimal import Decimal

from flask import (
    render_template, redirect, url_for,
    flash, abort, request
)
from flask_login import login_required, current_user
from flask_wtf import form
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Budget, Transaction
from app.forms import BudgetForm

from . import bp


@bp.route("/")
@login_required
def index():

    selected_month = request.args.get(
        "month", date.today().month, type=int
    )

    selected_year = request.args.get(
        "year", date.today().year, type=int
    )

    if not 1 <= selected_month <= 12:
        abort(400)

    if not 2000 <= selected_year <= 2100:
        abort(400)

    start_date = date(selected_year, selected_month, 1)

    if selected_month == 12:
        end_date = date(selected_year + 1, 1, 1)
    else:
        end_date = date(selected_year, selected_month + 1, 1)

    budgets = db.session.scalars(
        select(Budget).where(
            Budget.user_id == current_user.id,
            Budget.month == selected_month,
            Budget.year == selected_year
        ).order_by(Budget.category)
    ).all()

    spending_rows = db.session.execute(
        select(
            Transaction.category,
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            Transaction.user_id == current_user.id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date < end_date
        ).group_by(Transaction.category)
    ).all()

    spent_by_category = {
        category: Decimal(str(total))
        for category, total in spending_rows
    }

    budget_data = []

    for budget in budgets:

        spent = spent_by_category.get(
            budget.category, Decimal("0")
        )

        limit = Decimal(str(budget.monthly_limit))

        percentage = float((spent / limit) * 100)

        budget_data.append({
            "budget": budget,
            "spent": spent,
            "remaining": limit - spent,
            "percentage": percentage,
            "bar_width": min(percentage, 100),
            "exceeded": spent > limit
        })

    return render_template(
        "budgets/index.html",
        budget_data=budget_data,
        selected_month=selected_month,
        selected_year=selected_year,
        months=[(i, month_name[i]) for i in range(1, 13)],
        years=range(date.today().year - 2, date.today().year + 4)
    )


@bp.route("/add", methods=["GET", "POST"])
@login_required
def add():

    form = BudgetForm()

    if form.validate_on_submit():

        budget = Budget(
            user_id=current_user.id,
            category=form.category.data,
            monthly_limit=form.monthly_limit.data,
            month=int(form.month.data),
            year=int(form.year.data)
        )

        db.session.add(budget)

        try:
            db.session.commit()
            flash("Budget created successfully.", "success")
            return redirect(url_for("budgets.index"))

        except IntegrityError:
            db.session.rollback()
            flash(
                "A budget for this category and month already exists.",
                "danger"
            )
    print("BUDGET FORM ERRORS:", form.errors)
    return render_template(
        "budgets/form.html",
        form=form,
        title="Create Budget"
    )


@bp.route("/<int:budget_id>/edit", methods=["GET", "POST"])
@login_required
def edit(budget_id):

    budget = db.session.scalar(
        select(Budget).where(
            Budget.id == budget_id,
            Budget.user_id == current_user.id
        )
    )

    if budget is None:
        abort(404)

    form = BudgetForm()

    existing_year = str(budget.year)

    if existing_year not in dict(form.year.choices):
        form.year.choices.append(
            (existing_year, existing_year)
        )

    if request.method == "GET":

        form.category.data = budget.category
        form.monthly_limit.data = budget.monthly_limit
        form.month.data = str(budget.month)
        form.year.data = existing_year

    if form.validate_on_submit():

        budget.category = form.category.data
        budget.monthly_limit = form.monthly_limit.data
        budget.month = int(form.month.data)
        budget.year = int(form.year.data)

        try:
            db.session.commit()
            flash("Budget updated successfully.", "success")
            return redirect(url_for("budgets.index"))

        except IntegrityError:
            db.session.rollback()
            flash(
                "A budget for this category and month already exists.",
                "danger"
            )

    return render_template(
        "budgets/form.html",
        form=form,
        title="Edit Budget"
    )


@bp.route("/<int:budget_id>/delete", methods=["POST"])
@login_required
def delete(budget_id):

    budget = db.session.scalar(
        select(Budget).where(
            Budget.id == budget_id,
            Budget.user_id == current_user.id
        )
    )

    if budget is None:
        abort(404)

    db.session.delete(budget)
    db.session.commit()

    flash("Budget deleted successfully.", "success")

    return redirect(url_for("budgets.index"))