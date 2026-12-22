from datetime import date

from sqlalchemy import select
from app.models import Transaction, User

from app.extensions import db
from app.models import Transaction


def register_and_login(client, email):

    password = "SecurePass123!"

    client.post(
        "/auth/register",
        data={
            "display_name": "Test User",
            "email": email,
            "password": password,
            "confirm_password": password
        },
        follow_redirects=True
    )

    response = client.post(
        "/auth/login",
        data={
            "email": email,
            "password": password
        },
        follow_redirects=True
    )

    assert response.status_code == 200


def add_expense(client, description="Lunch"):

    response = client.post(
        "/transactions/add",
        data={
            "transaction_type": "expense",
            "amount": "250.00",
            "category": "Food",
            "transaction_date": date.today().isoformat(),
            "description": description
        },
        follow_redirects=True
    )

    assert response.status_code == 200


def test_login_required_routes(client):

    protected_routes = [
        "/dashboard/",
        "/transactions/",
        "/budgets/",
        "/reports/"
    ]

    for route in protected_routes:

        response = client.get(
            route,
            follow_redirects=False
        )

        assert response.status_code == 302


def test_transaction_creation_and_search(client):

    register_and_login(
        client,
        "user1@example.com"
    )

    add_expense(client, "Office Lunch")

    response = client.get(
        "/transactions/?q=Office"
    )

    assert response.status_code == 200
    assert b"Office Lunch" in response.data


def test_budget_creation_and_reports(client):

    register_and_login(
        client,
        "user2@example.com"
    )

    add_expense(client, "Monthly Food Expense")

    today = date.today()

    response = client.post(
        "/budgets/add",
        data={
            "category": "Food",
            "monthly_limit": "1000.00",
            "month": str(today.month),
            "year": str(today.year)
        },
        follow_redirects=True
    )

    assert response.status_code == 200

    budget_response = client.get("/budgets/")

    assert budget_response.status_code == 200
    assert b"Food" in budget_response.data

    reports_response = client.get(
        f"/reports/?start_date={today.isoformat()}&end_date={today.isoformat()}"
    )

    assert reports_response.status_code == 200
    assert b"Food" in reports_response.data

    csv_response = client.get(
        f"/reports/export.csv?start_date={today.isoformat()}&end_date={today.isoformat()}"
    )

    assert csv_response.status_code == 200
    assert "text/csv" in csv_response.content_type
    assert b"Monthly Food Expense" in csv_response.data


def test_user_cannot_delete_another_users_transaction(client):

    register_and_login(
        client,
        "owner@example.com"
    )

    add_expense(client, "Private Transaction")

    transaction = db.session.scalar(
        select(Transaction).where(
            Transaction.description == "Private Transaction"
        )
    )

    transaction_id = transaction.id

    # First user signs out
    client.post(
        "/auth/logout",
        follow_redirects=True
    )

    # Second user logs in
    register_and_login(
        client,
        "another@example.com"
    )

    # Second user attempts to delete first user's transaction
    response = client.post(
        f"/transactions/{transaction_id}/delete"
    )

    assert response.status_code == 404

def test_login_rate_limit(client):

    test_ip = "198.51.100.25"

    login_data = {
        "email": "unknown@example.com",
        "password": "WrongPassword123!"
    }

    # First 5 attempts should be allowed.
    for attempt in range(5):

        response = client.post(
            "/auth/login",
            data=login_data,
            environ_overrides={
                "REMOTE_ADDR": test_ip
            }
        )

        assert response.status_code == 200

    # 6th attempt should be rate limited.
    response = client.post(
        "/auth/login",
        data=login_data,
        environ_overrides={
            "REMOTE_ADDR": test_ip
        }
    )

    assert response.status_code == 429

def test_password_validation(client):

    # Weak password should be rejected.
    weak_response = client.post(
        "/auth/register",
        data={
            "display_name": "Weak User",
            "email": "weak@example.com",
            "password": "simplepassword",
            "confirm_password": "simplepassword"
        }
    )

    assert weak_response.status_code == 200

    weak_user = db.session.scalar(
        select(User).where(User.email == "weak@example.com")
    )

    assert weak_user is None

    # Strong password should be accepted.
    strong_response = client.post(
        "/auth/register",
        data={
            "display_name": "Strong User",
            "email": "strong@example.com",
            "password": "SecurePass123!",
            "confirm_password": "SecurePass123!"
        }
    )

    assert strong_response.status_code == 302

    strong_user = db.session.scalar(
        select(User).where(User.email == "strong@example.com")
    )

    assert strong_user is not None