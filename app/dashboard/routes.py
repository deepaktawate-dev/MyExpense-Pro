from datetime import date
from decimal import Decimal

from flask import render_template
from flask_login import login_required, current_user
from sqlalchemy import select, func

from app.extensions import db
from app.models import Transaction, Budget

from . import bp


def to_decimal(value):
    return Decimal(str(value or 0))


@bp.route("/")
@login_required
def index():

    today = date.today()

    # Current month date range
    month_start = today.replace(day=1)

    if today.month == 12:
        next_month_start = date(today.year + 1, 1, 1)
    else:
        next_month_start = date(
            today.year,
            today.month + 1,
            1
        )

    # --------------------------------
    # 1. All-time Financial Summary
    # --------------------------------

    total_income = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            Transaction.user_id == current_user.id,
            Transaction.transaction_type == "income"
        )
    )

    total_expenses = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            Transaction.user_id == current_user.id,
            Transaction.transaction_type == "expense"
        )
    )

    total_income = to_decimal(total_income)
    total_expenses = to_decimal(total_expenses)

    balance = total_income - total_expenses

    # --------------------------------
    # 1A. Earliest Transaction Date
    # Used for All-Time Details
    # --------------------------------

    earliest_transaction_date = db.session.scalar(
        select(
            func.min(Transaction.transaction_date)
        ).where(
            Transaction.user_id == current_user.id
        )
    )

    all_time_start_date = (
        earliest_transaction_date or today
    )

    # --------------------------------
    # 2. Current Month Summary
    # --------------------------------

    monthly_filters = [
        Transaction.user_id == current_user.id,
        Transaction.transaction_date >= month_start,
        Transaction.transaction_date < next_month_start
    ]

    monthly_income = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            *monthly_filters,
            Transaction.transaction_type == "income"
        )
    )

    monthly_expenses = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            *monthly_filters,
            Transaction.transaction_type == "expense"
        )
    )

    monthly_income = to_decimal(monthly_income)
    monthly_expenses = to_decimal(monthly_expenses)

    monthly_balance = monthly_income - monthly_expenses

    # --------------------------------
    # 3. Current Month Category Spending
    # --------------------------------

    category_rows = db.session.execute(
        select(
            Transaction.category,
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            *monthly_filters,
            Transaction.transaction_type == "expense"
        ).group_by(
            Transaction.category
        )
    ).all()

    category_spending = {
        category: to_decimal(amount)
        for category, amount in category_rows
    }

    # --------------------------------
    # 4. Current Month Budgets
    # --------------------------------

    budgets = db.session.scalars(
        select(Budget).where(
            Budget.user_id == current_user.id,
            Budget.month == today.month,
            Budget.year == today.year
        ).order_by(Budget.category)
    ).all()

    budget_data = []

    for budget in budgets:

        spent = category_spending.get(
            budget.category,
            Decimal("0")
        )

        limit = to_decimal(budget.monthly_limit)

        percentage = (
            float(spent / limit * 100)
            if limit > 0 else 0
        )

        budget_data.append({
            "budget": budget,
            "spent": spent,
            "limit": limit,
            "remaining": limit - spent,
            "percentage": percentage,
            "progress_width": min(percentage, 100),
            "exceeded": spent > limit,
            "attention": percentage >= 80
        })

    # Highest budget usage first
    budget_data.sort(
        key=lambda item: item["percentage"],
        reverse=True
    )

    # --------------------------------
    # 5. Budget Alerts
    # --------------------------------

    budget_alerts = [
        item for item in budget_data
        if item["attention"]
    ]

    # --------------------------------
    # 6. Recent Transactions
    # --------------------------------

    recent_transactions = db.session.scalars(
        select(Transaction).where(
            Transaction.user_id == current_user.id
        ).order_by(
            Transaction.transaction_date.desc(),
            Transaction.id.desc()
        ).limit(5)
    ).all()

    # --------------------------------
    # 7. Render Dashboard
    # --------------------------------

    return render_template(
        "dashboard/index.html",

        total_income=total_income,
        total_expenses=total_expenses,
        balance=balance,

        monthly_income=monthly_income,
        monthly_expenses=monthly_expenses,
        monthly_balance=monthly_balance,

        budget_data=budget_data,
        budget_alerts=budget_alerts,
        recent_transactions=recent_transactions,

        current_month_label=today.strftime("%B %Y"),

        all_time_start_date=all_time_start_date.isoformat(),
        month_start_date=month_start.isoformat(),
        today_date=today.isoformat()
    )