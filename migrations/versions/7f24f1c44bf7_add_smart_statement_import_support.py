"""Add smart statement import support

Revision ID: 7f24f1c44bf7
Revises: 56750e2823bb
Create Date: 2026-12-26

"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "7f24f1c44bf7"
down_revision = "56750e2823bb"
branch_labels = None
depends_on = None


# ==========================================
# UPGRADE
# ==========================================

def upgrade():

    # --------------------------------------
    # 1. Add PhonePe source fields
    #    to existing transactions table
    # --------------------------------------

    with op.batch_alter_table(
        "transactions",
        schema=None
    ) as batch_op:

        batch_op.add_column(
            sa.Column(
                "source",
                sa.String(length=20),
                server_default=sa.text("'manual'"),
                nullable=False
            )
        )

        batch_op.add_column(
            sa.Column(
                "external_transaction_id",
                sa.String(length=80),
                nullable=True
            )
        )

        batch_op.create_unique_constraint(
            "uq_transaction_user_source_external_id",
            [
                "user_id",
                "source",
                "external_transaction_id"
            ]
        )


    # --------------------------------------
    # 2. Statement Import Batch
    # --------------------------------------

    op.create_table(

        "statement_imports",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "user_id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "categorization_mode",
            sa.String(length=12),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.CheckConstraint(
            "categorization_mode IN ('automatic', 'manual')",
            name="check_statement_import_mode"
        ),

        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE"
        ),

        sa.PrimaryKeyConstraint("id")

    )


    op.create_index(
        "ix_statement_imports_user_id",
        "statement_imports",
        ["user_id"],
        unique=False
    )


    # --------------------------------------
    # 3. Statement Import Items
    # --------------------------------------

    op.create_table(

        "statement_import_items",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "import_id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "external_transaction_id",
            sa.String(length=80),
            nullable=False
        ),

        sa.Column(
            "transaction_date",
            sa.Date(),
            nullable=False
        ),

        sa.Column(
            "direction",
            sa.String(length=10),
            nullable=False
        ),

        sa.Column(
            "transaction_type",
            sa.String(length=10),
            nullable=False
        ),

        sa.Column(
            "amount",
            sa.Numeric(precision=12, scale=2),
            nullable=False
        ),

        sa.Column(
            "description",
            sa.String(length=160),
            nullable=False
        ),

        sa.Column(
            "category",
            sa.String(length=50),
            nullable=False
        ),

        sa.Column(
            "is_transfer",
            sa.Boolean(),
            nullable=False
        ),

        sa.Column(
            "needs_review",
            sa.Boolean(),
            nullable=False
        ),

        sa.Column(
            "selected",
            sa.Boolean(),
            nullable=False
        ),

        sa.CheckConstraint(
            "direction IN ('debit', 'credit')",
            name="check_import_item_direction"
        ),

        sa.CheckConstraint(
            "transaction_type IN ('income', 'expense')",
            name="check_import_item_type"
        ),

        sa.CheckConstraint(
            "amount > 0",
            name="check_import_item_amount_positive"
        ),

        sa.ForeignKeyConstraint(
            ["import_id"],
            ["statement_imports.id"],
            ondelete="CASCADE"
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.UniqueConstraint(
            "import_id",
            "external_transaction_id",
            name="uq_import_item_external_id"
        )

    )


    op.create_index(
        "ix_statement_import_items_import_id",
        "statement_import_items",
        ["import_id"],
        unique=False
    )


# ==========================================
# DOWNGRADE
# ==========================================

def downgrade():

    # --------------------------------------
    # 1. Remove statement import items
    # --------------------------------------

    op.drop_index(
        "ix_statement_import_items_import_id",
        table_name="statement_import_items"
    )

    op.drop_table(
        "statement_import_items"
    )


    # --------------------------------------
    # 2. Remove statement import batches
    # --------------------------------------

    op.drop_index(
        "ix_statement_imports_user_id",
        table_name="statement_imports"
    )

    op.drop_table(
        "statement_imports"
    )


    # --------------------------------------
    # 3. Remove PhonePe fields
    #    from transactions
    # --------------------------------------

    with op.batch_alter_table(
        "transactions",
        schema=None
    ) as batch_op:

        batch_op.drop_constraint(
            "uq_transaction_user_source_external_id",
            type_="unique"
        )

        batch_op.drop_column(
            "external_transaction_id"
        )

        batch_op.drop_column(
            "source"
        )