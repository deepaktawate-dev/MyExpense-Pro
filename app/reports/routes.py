import calendar
import csv
import io

from datetime import date
from decimal import Decimal

from flask import (
    render_template,
    request,
    abort,
    Response
)

from flask_login import login_required, current_user

from sqlalchemy import select, func

from app.extensions import db
from app.models import Transaction

from . import bp


def get_report_dates():

    today = date.today()
    default_start = today.replace(day=1)

    raw_start = request.args.get("start_date")
    raw_end = request.args.get("end_date")

    try:
        start_date = (
            date.fromisoformat(raw_start)
            if raw_start else default_start
        )

        end_date = (
            date.fromisoformat(raw_end)
            if raw_end else today
        )

    except ValueError:
        abort(400, description="Invalid date format.")

    if end_date < start_date:
        abort(400, description="End date cannot be before start date.")

    return start_date, end_date


def get_amount(value):

    return Decimal(str(value or 0))


@bp.route("/")
@login_required
def index():

    start_date, end_date = get_report_dates()

    common_filters = [
        Transaction.user_id == current_user.id,
        Transaction.transaction_date >= start_date,
        Transaction.transaction_date <= end_date
    ]

    # -------------------------
    # 1. Financial Summary
    # -------------------------

    income = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            *common_filters,
            Transaction.transaction_type == "income"
        )
    )

    expenses = db.session.scalar(
        select(
            func.coalesce(func.sum(Transaction.amount), 0)
        ).where(
            *common_filters,
            Transaction.transaction_type == "expense"
        )
    )

    income = get_amount(income)
    expenses = get_amount(expenses)

    net_balance = income - expenses

    # -------------------------
    # 2. Category Analysis
    # -------------------------

    category_rows = db.session.execute(
        select(
            Transaction.category,
            func.sum(Transaction.amount).label("total")
        ).where(
            *common_filters,
            Transaction.transaction_type == "expense"
        ).group_by(
            Transaction.category
        ).order_by(
            func.sum(Transaction.amount).desc()
        )
    ).all()

    category_data = []

    for category, total in category_rows:

        amount = get_amount(total)

        percentage = (
            float(amount / expenses * 100)
            if expenses else 0
        )

        category_data.append({
            "category": category,
            "amount": amount,
            "percentage": percentage
        })

    # -------------------------
    # 3. Monthly Trends
    # -------------------------

    monthly_data = []

    current_month = date(
        start_date.year,
        start_date.month,
        1
    )

    while current_month <= end_date:

        last_day = calendar.monthrange(
            current_month.year,
            current_month.month
        )[1]

        period_start = max(
            start_date,
            current_month
        )

        period_end = min(
            end_date,
            date(
                current_month.year,
                current_month.month,
                last_day
            )
        )

        rows = db.session.execute(
            select(
                Transaction.transaction_type,
                func.sum(Transaction.amount)
            ).where(
                Transaction.user_id == current_user.id,
                Transaction.transaction_date >= period_start,
                Transaction.transaction_date <= period_end
            ).group_by(
                Transaction.transaction_type
            )
        ).all()

        month_income = Decimal("0")
        month_expenses = Decimal("0")

        for transaction_type, amount in rows:

            if transaction_type == "income":
                month_income = get_amount(amount)

            elif transaction_type == "expense":
                month_expenses = get_amount(amount)

        monthly_data.append({
            "label": current_month.strftime("%b %Y"),
            "income": month_income,
            "expenses": month_expenses
        })

        # Move to next month
        if current_month.month == 12:

            current_month = date(
                current_month.year + 1,
                1,
                1
            )

        else:

            current_month = date(
                current_month.year,
                current_month.month + 1,
                1
            )

    # Calculate chart widths
    max_month_amount = max(
        (
            max(item["income"], item["expenses"])
            for item in monthly_data
        ),
        default=Decimal("0")
    )

    for item in monthly_data:

        if max_month_amount > 0:

            item["income_width"] = float(
                item["income"] / max_month_amount * 100
            )

            item["expense_width"] = float(
                item["expenses"] / max_month_amount * 100
            )

        else:

            item["income_width"] = 0
            item["expense_width"] = 0

    return render_template(
        "reports/index.html",
        start_date=start_date,
        end_date=end_date,
        income=income,
        expenses=expenses,
        net_balance=net_balance,
        category_data=category_data,
        monthly_data=monthly_data
    )


@bp.route("/export.csv")
@login_required
def export_csv():

    start_date, end_date = get_report_dates()

    transactions = db.session.scalars(
        select(Transaction).where(
            Transaction.user_id == current_user.id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date
        ).order_by(
            Transaction.transaction_date.desc(),
            Transaction.id.desc()
        )
    ).all()

    output = io.StringIO()

    writer = csv.writer(output)

    writer.writerow([
        "Date",
        "Type",
        "Category",
        "Description",
        "Amount"
    ])

    def safe_csv_value(value):

        value = str(value or "")

        if value.lstrip().startswith(("=", "+", "-", "@")):
            value = "'" + value

        return value

    for transaction in transactions:

        writer.writerow([
            transaction.transaction_date.isoformat(),
            safe_csv_value(transaction.transaction_type),
            safe_csv_value(transaction.category),
            safe_csv_value(transaction.description),
            f"{transaction.amount:.2f}"
        ])

    filename = (
        f"myexpense_{start_date}_{end_date}.csv"
    )

    return Response(
        "\ufeff" + output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{filename}"'
            )
        }
    )