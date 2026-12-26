from decimal import Decimal
from datetime import date, datetime, timezone

from flask_login import UserMixin

from sqlalchemy import (
    String,
    DateTime,
    Date,
    Numeric,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Boolean,
    text,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from .extensions import db


# ==========================================
# USER
# ==========================================

class User(UserMixin, db.Model):

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)

    display_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=False
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    transactions: Mapped[list["Transaction"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )

    budgets: Mapped[list["Budget"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )

    statement_imports: Mapped[list["StatementImport"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User {self.email}>"


# ==========================================
# TRANSACTION
# ==========================================

class Transaction(db.Model):

    __tablename__ = "transactions"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="check_transaction_amount_positive"
        ),

        CheckConstraint(
            "transaction_type IN ('income', 'expense')",
            name="check_transaction_type"
        ),

        # Prevent importing the same external transaction
        # more than once for the same user and source.
        #
        # NULL external_transaction_id values are allowed
        # for manually created transactions.
        UniqueConstraint(
            "user_id",
            "source",
            "external_transaction_id",
            name="uq_transaction_user_source_external_id"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    transaction_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True
    )

    transaction_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True
    )

    # manual = normal form entry
    # phonepe = imported from PhonePe statement
    source: Mapped[str] = mapped_column(
        String(20),
        default="manual",
        server_default=text("'manual'"),
        nullable=False
    )

    # Original PhonePe Transaction ID.
    # NULL for transactions entered manually.
    external_transaction_id: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="transactions"
    )

    def __repr__(self) -> str:
        return (
            f"<Transaction {self.id}: "
            f"{self.transaction_type} {self.amount}>"
        )


# ==========================================
# BUDGET
# ==========================================

class Budget(db.Model):

    __tablename__ = "budgets"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "category",
            "month",
            "year",
            name="uq_user_category_month_year"
        ),

        CheckConstraint(
            "monthly_limit > 0",
            name="check_budget_limit_positive"
        ),

        CheckConstraint(
            "month >= 1 AND month <= 12",
            name="check_budget_month"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )

    monthly_limit: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    month: Mapped[int] = mapped_column(
        nullable=False
    )

    year: Mapped[int] = mapped_column(
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="budgets"
    )


# ==========================================
# STATEMENT IMPORT BATCH
# ==========================================

class StatementImport(db.Model):

    __tablename__ = "statement_imports"

    __table_args__ = (
        CheckConstraint(
            "categorization_mode IN ('automatic', 'manual')",
            name="check_statement_import_mode"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    categorization_mode: Mapped[str] = mapped_column(
        String(12),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    user: Mapped["User"] = relationship(
        back_populates="statement_imports"
    )

    items: Mapped[list["StatementImportItem"]] = relationship(
        back_populates="statement_import",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<StatementImport {self.id}>"


# ==========================================
# STATEMENT IMPORT ITEM
# ==========================================

class StatementImportItem(db.Model):

    __tablename__ = "statement_import_items"

    __table_args__ = (
        UniqueConstraint(
            "import_id",
            "external_transaction_id",
            name="uq_import_item_external_id"
        ),

        CheckConstraint(
            "amount > 0",
            name="check_import_item_amount_positive"
        ),

        CheckConstraint(
            "direction IN ('debit', 'credit')",
            name="check_import_item_direction"
        ),

        CheckConstraint(
            "transaction_type IN ('income', 'expense')",
            name="check_import_item_type"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    import_id: Mapped[int] = mapped_column(
        ForeignKey("statement_imports.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    external_transaction_id: Mapped[str] = mapped_column(
        String(80),
        nullable=False
    )

    transaction_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    direction: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    transaction_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False
    )

    description: Mapped[str] = mapped_column(
        String(160),
        nullable=False
    )

    category: Mapped[str] = mapped_column(
        String(50),
        default="Other",
        nullable=False
    )

    # Transfers are flagged separately because we cannot
    # safely assume they are normal expenses.
    is_transfer: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    # Credits and uncertain categories need user review.
    needs_review: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )

    # Transfers will start unchecked in the preview.
    selected: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    statement_import: Mapped["StatementImport"] = relationship(
        back_populates="items"
    )

    def __repr__(self) -> str:
        return (
            f"<StatementImportItem "
            f"{self.external_transaction_id}>"
        )