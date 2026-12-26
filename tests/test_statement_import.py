from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from io import BytesIO

from sqlalchemy import select, func

from app.extensions import db

from app.models import (
    User,
    Transaction,
    StatementImport,
    StatementImportItem
)

from app.transactions.statement_parser import (
    parse_single_transaction,
    categorize_phonepe_transaction
)


# ==========================================
# TEST HELPERS
# ==========================================

def register_and_login(
    client,
    email,
    test_ip="198.51.100.31"
):

    password = "SecurePass123!"

    client.post(
        "/auth/register",
        data={
            "display_name": "Import Test User",
            "email": email,
            "password": password,
            "confirm_password": password
        },
        follow_redirects=True,
        environ_overrides={
            "REMOTE_ADDR": test_ip
        }
    )

    response = client.post(
        "/auth/login",
        data={
            "email": email,
            "password": password
        },
        follow_redirects=True,
        environ_overrides={
            "REMOTE_ADDR": test_ip
        }
    )

    assert response.status_code == 200


def sample_transactions():

    return [

        {
            "external_transaction_id": "T202612250001",
            "transaction_date": date(2026, 12, 25),
            "direction": "debit",
            "transaction_type": "expense",
            "amount": Decimal("250.00"),
            "description": "Paid to PARAMPARA VEG"
        },

        {
            "external_transaction_id": "T202612250002",
            "transaction_date": date(2026, 12, 25),
            "direction": "debit",
            "transaction_type": "expense",
            "amount": Decimal("150.00"),
            "description": "Paid to UNKNOWN MERCHANT"
        },

        {
            "external_transaction_id": "T202612250003",
            "transaction_date": date(2026, 12, 25),
            "direction": "credit",
            "transaction_type": "income",
            "amount": Decimal("500.00"),
            "description": "Received from TEST PERSON"
        },

        {
            "external_transaction_id": "T202612250004",
            "transaction_date": date(2026, 12, 25),
            "direction": "debit",
            "transaction_type": "expense",
            "amount": Decimal("1000.00"),
            "description": "Transfer to savings account"
        }

    ]


def upload_test_statement(
    client,
    monkeypatch,
    records,
    mode="automatic"
):

    monkeypatch.setattr(
        "app.transactions.routes.extract_phonepe_transactions",
        lambda pdf_bytes: records
    )

    response = client.post(
        "/transactions/import",
        data={
            "categorization_mode": mode,
            "statement_pdf": (
                BytesIO(b"%PDF-1.4 test statement"),
                "phonepe_test.pdf"
            )
        },
        content_type="multipart/form-data",
        follow_redirects=False
    )

    assert response.status_code == 302

    location = response.headers["Location"]

    import_id = int(
        location.rstrip("/").split("/")[-2]
    )

    return import_id


def get_import_items(import_id):

    items = db.session.scalars(
        select(StatementImportItem).where(
            StatementImportItem.import_id == import_id
        )
    ).all()

    return {
        item.external_transaction_id: item
        for item in items
    }


# ==========================================
# TEST 1: INLINE AMOUNT PARSING
# ==========================================

def test_parser_handles_inline_amount_and_description():

    transaction_id = "T2612251736220906274067"

    lines = [

        "Date Transaction Details Type Amount",

        "Dec 25, 2026",

        "05:36 pm",

        "DEBIT ₹250.00Paid to PARAMPARA VEG",

        f"Transaction ID {transaction_id}"

    ]

    transaction = parse_single_transaction(
        lines=lines,
        start_index=0,
        id_index=4,
        transaction_id=transaction_id
    )

    assert transaction["direction"] == "debit"

    assert transaction["transaction_type"] == "expense"

    assert transaction["amount"] == Decimal("250.00")

    assert transaction["description"] == "Paid to PARAMPARA VEG"

    assert transaction["transaction_date"] == date(2026, 12, 25)


# ==========================================
# TEST 2: CATEGORY CLASSIFICATION
# ==========================================

def test_categorization_rules():

    food_result = categorize_phonepe_transaction(
        "Paid to PARAMPARA VEG",
        "debit"
    )

    assert food_result == (
        "Food",
        False,
        False,
        True
    )

    unknown_result = categorize_phonepe_transaction(
        "Paid to UNKNOWN MERCHANT",
        "debit"
    )

    assert unknown_result == (
        "Other",
        True,
        False,
        False
    )

    credit_result = categorize_phonepe_transaction(
        "Received from TEST PERSON",
        "credit"
    )

    assert credit_result == (
        "Other",
        True,
        False,
        False
    )

    # A credit can also be a transfer.
    credit_transfer_result = categorize_phonepe_transaction(
        "Transfer from savings account",
        "credit"
    )

    assert credit_transfer_result == (
        "Other",
        True,
        True,
        False
    )


# ==========================================
# TEST 3: AUTOMATIC IMPORT
# ==========================================

def test_automatic_import_preview_and_confirmation(
    client,
    monkeypatch
):

    register_and_login(
        client,
        "autoimport@example.com"
    )

    records = sample_transactions()

    import_id = upload_test_statement(
        client,
        monkeypatch,
        records,
        mode="automatic"
    )

    # Open preview page.
    response = client.get(
        f"/transactions/import/{import_id}/preview"
    )

    assert response.status_code == 200

    assert b"Review Transactions" in response.data

    items = get_import_items(import_id)

    assert len(items) == 4

    food_item = items["T202612250001"]

    unknown_item = items["T202612250002"]

    credit_item = items["T202612250003"]

    transfer_item = items["T202612250004"]

    # Confident Food classification.
    assert food_item.category == "Food"
    assert food_item.selected is True
    assert food_item.needs_review is False

    # Unknown merchant.
    assert unknown_item.category == "Other"
    assert unknown_item.needs_review is True
    assert unknown_item.selected is False

    # Credit requires review.
    assert credit_item.direction == "credit"
    assert credit_item.selected is False
    assert credit_item.needs_review is True

    # Transfer must not be imported.
    assert transfer_item.is_transfer is True
    assert transfer_item.selected is False

    # Confirm only Food transaction.
    response = client.post(
        f"/transactions/import/{import_id}/confirm",
        data={
            f"category_{food_item.id}": "Food",
            f"selected_{food_item.id}": "on"
        },
        follow_redirects=False
    )

    assert response.status_code == 302

    # Verify imported database records.
    transactions = db.session.scalars(
        select(Transaction)
    ).all()

    assert len(transactions) == 1

    assert transactions[0].source == "phonepe"

    assert transactions[0].category == "Food"

    assert (
        transactions[0].external_transaction_id
        == "T202612250001"
    )

    # Temporary batch must be removed.
    batch = db.session.get(
        StatementImport,
        import_id
    )

    assert batch is None


# ==========================================
# TEST 4: MANUAL CATEGORIZATION
# ==========================================

def test_manual_categorization_requires_user_selection(
    client,
    monkeypatch
):

    register_and_login(
        client,
        "manualimport@example.com"
    )

    records = sample_transactions()[:1]

    import_id = upload_test_statement(
        client,
        monkeypatch,
        records,
        mode="manual"
    )

    items = get_import_items(import_id)

    item = items["T202612250001"]

    assert item.category == "Other"

    assert item.needs_review is True

    assert item.selected is False

    # User manually selects Food and enables import.
    response = client.post(
        f"/transactions/import/{import_id}/preview",
        data={
            f"category_{item.id}": "Food",
            f"selected_{item.id}": "on"
        },
        follow_redirects=False
    )

    assert response.status_code == 302

    db.session.refresh(item)

    assert item.category == "Food"

    assert item.selected is True

    assert item.needs_review is False

    # Confirm the manually reviewed item.
    response = client.post(
        f"/transactions/import/{import_id}/confirm",
        data={
            f"category_{item.id}": "Food",
            f"selected_{item.id}": "on"
        },
        follow_redirects=False
    )

    assert response.status_code == 302

    transaction = db.session.scalar(
        select(Transaction).where(
            Transaction.external_transaction_id
            == "T202612250001"
        )
    )

    assert transaction is not None

    assert transaction.category == "Food"


# ==========================================
# TEST 5: USER OWNERSHIP
# ==========================================

def test_user_cannot_access_another_users_import(
    client,
    monkeypatch
):

    register_and_login(
        client,
        "ownerimport@example.com",
        test_ip="198.51.100.41"
    )

    import_id = upload_test_statement(
        client,
        monkeypatch,
        sample_transactions()[:1]
    )

    # Owner logs out.
    client.post(
        "/auth/logout",
        follow_redirects=True
    )

    # Another user logs in.
    register_and_login(
        client,
        "otherimport@example.com",
        test_ip="198.51.100.42"
    )

    response = client.get(
        f"/transactions/import/{import_id}/preview"
    )

    assert response.status_code == 404


# ==========================================
# TEST 6: DUPLICATE PROTECTION
# ==========================================

def test_duplicate_phonepe_transaction_is_not_imported_twice(
    client,
    monkeypatch
):

    register_and_login(
        client,
        "duplicateimport@example.com"
    )

    records = sample_transactions()[:1]

    # First import.
    first_import_id = upload_test_statement(
        client,
        monkeypatch,
        records
    )

    first_item = next(
        iter(get_import_items(first_import_id).values())
    )

    response = client.post(
        f"/transactions/import/{first_import_id}/confirm",
        data={
            f"category_{first_item.id}": "Food",
            f"selected_{first_item.id}": "on"
        },
        follow_redirects=False
    )

    assert response.status_code == 302

    # Second import of the same PhonePe transaction.
    second_import_id = upload_test_statement(
        client,
        monkeypatch,
        records
    )

    preview = client.get(
        f"/transactions/import/{second_import_id}/preview"
    )

    assert preview.status_code == 200

    assert b"Duplicate" in preview.data

    second_item = next(
        iter(get_import_items(second_import_id).values())
    )

    # Try to import the duplicate again.
    response = client.post(
        f"/transactions/import/{second_import_id}/confirm",
        data={
            f"category_{second_item.id}": "Food",
            f"selected_{second_item.id}": "on"
        },
        follow_redirects=False
    )

    assert response.status_code == 302

    # Only the original transaction must exist.
    count = db.session.scalar(
        select(func.count(Transaction.id))
    )

    assert count == 1
# ==========================================
# TEST 7: UPLOAD RATE LIMIT
# ==========================================

def test_statement_upload_rate_limit(
    client,
    monkeypatch
):

    register_and_login(
        client,
        "ratelimit@example.com",
        test_ip="198.51.100.51"
    )

    monkeypatch.setattr(
        "app.transactions.routes.extract_phonepe_transactions",
        lambda pdf_bytes: sample_transactions()[:1]
    )

    # First five uploads should be accepted.
    for attempt in range(5):

        response = client.post(
            "/transactions/import",
            data={
                "categorization_mode": "automatic",
                "statement_pdf": (
                    BytesIO(b"%PDF-1.4 test"),
                    f"statement_{attempt}.pdf"
                )
            },
            content_type="multipart/form-data"
        )

        assert response.status_code == 302

    # Sixth upload should be rate limited.
    response = client.post(
        "/transactions/import",
        data={
            "categorization_mode": "automatic",
            "statement_pdf": (
                BytesIO(b"%PDF-1.4 test"),
                "statement_6.pdf"
            )
        },
        content_type="multipart/form-data"
    )

    assert response.status_code == 429


# ==========================================
# TEST 8: EXPIRED PREVIEW CLEANUP
# ==========================================

def test_expired_statement_previews_are_deleted(
    client
):

    register_and_login(
        client,
        "cleanup@example.com"
    )

    user = db.session.scalar(
        select(User).where(
            User.email == "cleanup@example.com"
        )
    )

    now = datetime.now(timezone.utc)

    expired_batch = StatementImport(
        user_id=user.id,
        categorization_mode="automatic",
        created_at=now - timedelta(hours=25)
    )

    recent_batch = StatementImport(
        user_id=user.id,
        categorization_mode="automatic",
        created_at=now - timedelta(hours=1)
    )

    db.session.add_all([
        expired_batch,
        recent_batch
    ])

    db.session.commit()

    expired_id = expired_batch.id
    recent_id = recent_batch.id

    # Import page triggers expired preview cleanup.
    response = client.get(
        "/transactions/import"
    )

    assert response.status_code == 200

    # Expired batch must be deleted.
    assert db.session.get(
        StatementImport,
        expired_id
    ) is None

    # Recent batch must remain.
    assert db.session.get(
        StatementImport,
        recent_id
    ) is not None