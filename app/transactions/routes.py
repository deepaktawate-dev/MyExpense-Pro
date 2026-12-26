from datetime import date, datetime, timedelta, timezone

from flask import (
    current_app,
    render_template,
    redirect,
    url_for,
    flash,
    abort,
    request
)

from flask_login import login_required, current_user

from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError

from wtforms.fields import SelectChoice

from app.extensions import db, limiter

from app.models import (
    Transaction,
    StatementImport,
    StatementImportItem
)

from app.forms import TransactionForm

from .statement_parser import (
    extract_phonepe_transactions,
    categorize_phonepe_transaction,
    StatementParseError
)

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


# ==========================================
# FORM CATEGORY CONFIGURATION
# ==========================================

def configure_category_choices(form):

    transaction_type = form.transaction_type.data

    if (
        request.method == "GET"
        and transaction_type not in CATEGORY_RULES
    ):

        transaction_type = "expense"

        form.transaction_type.data = transaction_type

    allowed_categories = CATEGORY_RULES.get(
        transaction_type,
        []
    )

    form.category.choices = [
        SelectChoice(category, category)
        for category in allowed_categories
    ]


# ==========================================
# STATEMENT IMPORT RATE LIMIT IDENTITY
# ==========================================

def statement_import_rate_limit_key():

    if current_user.is_authenticated:

        return f"user:{current_user.get_id()}"

    return request.remote_addr or "unknown"


# ==========================================
# EXPIRED STATEMENT PREVIEW CLEANUP
# ==========================================

def cleanup_expired_statement_imports():
    """
    Delete temporary statement import batches
    older than 24 hours.

    This cleanup runs when an import-related
    route is accessed. It is not a background job.
    """

    expiration_time = (
        datetime.now(timezone.utc)
        - timedelta(hours=24)
    )

    expired_batches = db.session.scalars(
        select(StatementImport).where(
            StatementImport.created_at < expiration_time
        )
    ).all()

    deleted_count = len(expired_batches)

    for batch in expired_batches:

        db.session.delete(batch)

    if deleted_count:

        db.session.commit()

        current_app.logger.info(
            "Expired statement imports cleaned: %s",
            deleted_count
        )

    return deleted_count


# ==========================================
# DUPLICATE DETECTION
# ==========================================

def get_duplicate_ids(user_id, items):
    """
    Find PhonePe transaction IDs already imported
    by the current user.
    """

    external_ids = [
        item.external_transaction_id
        for item in items
    ]

    if not external_ids:

        return set()

    existing_ids = db.session.scalars(
        select(Transaction.external_transaction_id)
        .where(
            Transaction.user_id == user_id,
            Transaction.source == "phonepe",
            Transaction.external_transaction_id.in_(
                external_ids
            )
        )
    ).all()

    return set(existing_ids)


# ==========================================
# APPLY PREVIEW FORM DATA
# ==========================================

def apply_preview_form(items, duplicate_ids):
    """
    Validate and apply categories and selections
    submitted by the preview form.

    Used by Save Preview and Confirm Import.
    """

    for item in items:

        allowed_categories = CATEGORY_RULES.get(
            item.transaction_type,
            []
        )

        submitted_category = request.form.get(
            f"category_{item.id}",
            item.category
        )

        if submitted_category not in allowed_categories:

            return False

        item.category = submitted_category

        item.needs_review = (
            submitted_category == "Other"
        )

        is_duplicate = (
            item.external_transaction_id in duplicate_ids
        )

        # Transfers and duplicate records cannot be imported.
        item.selected = (
            request.form.get(
                f"selected_{item.id}"
            ) == "on"
            and not item.is_transfer
            and not is_duplicate
        )

    return True


# ==========================================
# TRANSACTION LIST
# ==========================================

@bp.route("/")
@login_required
def index():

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

        abort(
            400,
            description="Invalid date format."
        )

    if type_filter not in ("", "income", "expense"):

        abort(
            400,
            description="Invalid transaction type."
        )

    if category_filter and len(category_filter) > 50:

        abort(
            400,
            description="Invalid category."
        )

    if (
        start_date
        and end_date
        and end_date < start_date
    ):

        abort(
            400,
            description="End date cannot be before start date."
        )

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

    page = request.args.get(
        "page",
        1,
        type=int
    )

    pagination = db.paginate(
        stmt,
        page=page,
        per_page=10,
        error_out=False
    )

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

        return redirect(
            url_for("transactions.index")
        )

    return render_template(
        "transactions/form.html",
        form=form,
        page_title="Add Transaction"
    )


# ==========================================
# EDIT TRANSACTION
# ==========================================

@bp.route(
    "/<int:transaction_id>/edit",
    methods=["GET", "POST"]
)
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

    configure_category_choices(form)

    if form.validate_on_submit():

        transaction.transaction_type = (
            form.transaction_type.data
        )

        transaction.amount = form.amount.data

        transaction.category = form.category.data

        transaction.transaction_date = (
            form.transaction_date.data
        )

        transaction.description = (
            form.description.data.strip()
            if form.description.data else None
        )

        db.session.commit()

        flash(
            "Transaction updated successfully.",
            "success"
        )

        return redirect(
            url_for("transactions.index")
        )

    return render_template(
        "transactions/form.html",
        form=form,
        page_title="Edit Transaction"
    )


# ==========================================
# DELETE TRANSACTION
# ==========================================

@bp.route(
    "/<int:transaction_id>/delete",
    methods=["POST"]
)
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

    return redirect(
        url_for("transactions.index")
    )


# ==========================================
# SMART STATEMENT IMPORT - UPLOAD
# ==========================================

@bp.route(
    "/import",
    methods=["GET", "POST"]
)
@login_required
@limiter.limit(
    "5 per hour",
    key_func=statement_import_rate_limit_key,
    methods=["POST"]
)
def import_statement():

    cleanup_expired_statement_imports()

    if request.method == "GET":

        return render_template(
            "transactions/import.html"
        )

    # --------------------------------------
    # Categorization mode
    # --------------------------------------

    mode = request.form.get(
        "categorization_mode",
        ""
    )

    if mode not in ("automatic", "manual"):

        flash(
            "Please select a valid categorization mode.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    # --------------------------------------
    # Uploaded file
    # --------------------------------------

    uploaded_file = request.files.get(
        "statement_pdf"
    )

    if (
        not uploaded_file
        or not uploaded_file.filename
    ):

        flash(
            "Please select a PhonePe PDF statement.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    if not uploaded_file.filename.lower().endswith(".pdf"):

        flash(
            "Only PDF statement files are supported.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    # --------------------------------------
    # File size validation
    # --------------------------------------

    pdf_bytes = uploaded_file.read()

    max_size = int(
        current_app.config.get(
            "MAX_CONTENT_LENGTH",
            2 * 1024 * 1024
        )
    )

    if (
        not pdf_bytes
        or len(pdf_bytes) > max_size
    ):

        flash(
            "The PDF is empty or exceeds the upload size limit.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    # --------------------------------------
    # PDF signature validation
    # --------------------------------------

    if not pdf_bytes.startswith(b"%PDF-"):

        flash(
            "The uploaded file is not a valid PDF.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    # --------------------------------------
    # Extract transactions
    # --------------------------------------

    try:

        extracted_transactions = extract_phonepe_transactions(
            pdf_bytes
        )

    except StatementParseError as exc:

        flash(
            str(exc),
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    if not extracted_transactions:

        flash(
            "No transactions were found in this statement.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    # --------------------------------------
    # Create import batch
    # --------------------------------------

    import_batch = StatementImport(
        user_id=current_user.id,
        categorization_mode=mode
    )

    db.session.add(import_batch)

    try:

        db.session.flush()

        for record in extracted_transactions:

            (
                suggested_category,
                needs_review,
                is_transfer,
                _suggested_selected
            ) = categorize_phonepe_transaction(
                record["description"],
                record["direction"]
            )

            if mode == "manual":

                category = "Other"

                needs_review = True

            else:

                category = suggested_category

            # Only confident automatic debit categories
            # are preselected.

            selected = (
                mode == "automatic"
                and not needs_review
                and record["direction"] == "debit"
                and not is_transfer
            )

            item = StatementImportItem(

                import_id=import_batch.id,

                external_transaction_id=(
                    record["external_transaction_id"]
                ),

                transaction_date=(
                    record["transaction_date"]
                ),

                direction=record["direction"],

                transaction_type=(
                    record["transaction_type"]
                ),

                amount=record["amount"],

                description=record["description"][:160],

                category=category,

                is_transfer=is_transfer,

                needs_review=needs_review,

                selected=selected

            )

            db.session.add(item)

        db.session.commit()

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Statement import staging failed."
        )

        flash(
            "The statement could not be prepared. Please try again.",
            "error"
        )

        return redirect(
            url_for("transactions.import_statement")
        )

    flash(
        f"{len(extracted_transactions)} transactions extracted successfully.",
        "success"
    )

    return redirect(
        url_for(
            "transactions.import_preview",
            import_id=import_batch.id
        )
    )


# ==========================================
# STATEMENT IMPORT PREVIEW
# ==========================================

@bp.route(
    "/import/<int:import_id>/preview",
    methods=["GET", "POST"]
)
@login_required
def import_preview(import_id):

    cleanup_expired_statement_imports()

    import_batch = db.session.scalar(
        select(StatementImport).where(
            StatementImport.id == import_id,
            StatementImport.user_id == current_user.id
        )
    )

    if import_batch is None:

        abort(404)

    items = db.session.scalars(
        select(StatementImportItem)
        .where(
            StatementImportItem.import_id == import_batch.id
        )
        .order_by(
            StatementImportItem.transaction_date.desc(),
            StatementImportItem.id.asc()
        )
    ).all()

    duplicate_ids = get_duplicate_ids(
        current_user.id,
        items
    )

    # --------------------------------------
    # Save preview changes
    # --------------------------------------

    if request.method == "POST":

        valid = apply_preview_form(
            items,
            duplicate_ids
        )

        if not valid:

            db.session.rollback()

            flash(
                "An invalid category was submitted. Please check the preview.",
                "error"
            )

            return redirect(
                url_for(
                    "transactions.import_preview",
                    import_id=import_id
                )
            )

        db.session.commit()

        flash(
            "Preview changes saved.",
            "success"
        )

        return redirect(
            url_for(
                "transactions.import_preview",
                import_id=import_id
            )
        )

    return render_template(
        "transactions/import_preview.html",
        import_batch=import_batch,
        items=items,
        duplicate_ids=duplicate_ids,
        category_rules=CATEGORY_RULES
    )


# ==========================================
# CONFIRM STATEMENT IMPORT
# ==========================================

@bp.route(
    "/import/<int:import_id>/confirm",
    methods=["POST"]
)
@login_required
def confirm_import(import_id):

    cleanup_expired_statement_imports()

    import_batch = db.session.scalar(
        select(StatementImport).where(
            StatementImport.id == import_id,
            StatementImport.user_id == current_user.id
        )
    )

    if import_batch is None:

        abort(404)

    items = db.session.scalars(
        select(StatementImportItem)
        .where(
            StatementImportItem.import_id == import_batch.id
        )
    ).all()

    duplicate_ids = get_duplicate_ids(
        current_user.id,
        items
    )

    # Apply latest submitted form values.
    # Prevent stale categories or checkbox selections.

    valid = apply_preview_form(
        items,
        duplicate_ids
    )

    if not valid:

        db.session.rollback()

        flash(
            "An invalid category was submitted. Please review the statement again.",
            "error"
        )

        return redirect(
            url_for(
                "transactions.import_preview",
                import_id=import_id
            )
        )

    imported_count = 0

    duplicate_count = 0

    transfer_count = 0

    unselected_count = 0

    # --------------------------------------
    # Create transactions
    # --------------------------------------

    for item in items:

        if item.external_transaction_id in duplicate_ids:

            duplicate_count += 1

            continue

        if item.is_transfer:

            transfer_count += 1

            continue

        if not item.selected:

            unselected_count += 1

            continue

        allowed_categories = CATEGORY_RULES.get(
            item.transaction_type,
            []
        )

        if item.category not in allowed_categories:

            db.session.rollback()

            flash(
                "An invalid category was found. Please review the statement again.",
                "error"
            )

            return redirect(
                url_for(
                    "transactions.import_preview",
                    import_id=import_id
                )
            )

        transaction = Transaction(

            user_id=current_user.id,

            transaction_type=item.transaction_type,

            amount=item.amount,

            category=item.category,

            description=item.description[:120],

            transaction_date=item.transaction_date,

            source="phonepe",

            external_transaction_id=(
                item.external_transaction_id
            )

        )

        db.session.add(transaction)

        imported_count += 1

    # --------------------------------------
    # Prevent empty imports
    # --------------------------------------

    if imported_count == 0:

        db.session.rollback()

        flash(
            "No eligible transactions were selected. "
            "Select at least one non-duplicate, non-transfer transaction.",
            "error"
        )

        return redirect(
            url_for(
                "transactions.import_preview",
                import_id=import_id
            )
        )

    # --------------------------------------
    # Delete temporary preview batch
    # --------------------------------------

    db.session.delete(import_batch)

    try:

        db.session.commit()

    except IntegrityError:

        db.session.rollback()

        flash(
            "Some transactions were already imported. "
            "Please review the statement again.",
            "error"
        )

        return redirect(
            url_for("transactions.index")
        )

    # --------------------------------------
    # Success message
    # --------------------------------------

    flash(
        f"Import completed: {imported_count} transactions imported, "
        f"{duplicate_count} duplicates skipped, "
        f"{transfer_count} transfers excluded, "
        f"{unselected_count} unselected transactions skipped.",
        "success"
    )

    return redirect(
        url_for("transactions.index")
    )


# ==========================================
# CANCEL STATEMENT IMPORT
# ==========================================

@bp.route(
    "/import/<int:import_id>/cancel",
    methods=["POST"]
)
@login_required
def cancel_import(import_id):

    cleanup_expired_statement_imports()

    import_batch = db.session.scalar(
        select(StatementImport).where(
            StatementImport.id == import_id,
            StatementImport.user_id == current_user.id
        )
    )

    if import_batch is None:

        abort(404)

    db.session.delete(import_batch)

    db.session.commit()

    flash(
        "Statement import cancelled.",
        "info"
    )

    return redirect(
        url_for("transactions.index")
    )