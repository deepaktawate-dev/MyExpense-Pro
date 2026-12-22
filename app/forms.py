
from datetime import date
from decimal import Decimal

from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    PasswordField,
    BooleanField,
    SubmitField,
    SelectField,
    DecimalField,
    DateField,
    TextAreaField,
)

from wtforms.fields import SelectChoice

from wtforms.validators import (
    DataRequired,
    Email,
    Length,
    EqualTo,
    NumberRange,
    Optional,
    Regexp,
)


# ==========================================
# REGISTRATION FORM
# ==========================================

class RegistrationForm(FlaskForm):

    display_name = StringField(
        "Full Name",
        validators=[
            DataRequired(),
            Length(min=2, max=80)
        ]
    )

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email(),
            Length(max=255)
        ]
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(),
            Length(
                min=12,
                max=128,
                message="Password must be between 12 and 128 characters."
            ),
            Regexp(
                r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).+$",
                message=(
                    "Password must contain at least one uppercase letter, "
                    "one lowercase letter, one number and one special character."
                )
            )
        ]
    )

    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo(
                "password",
                message="Passwords must match."
            )
        ]
    )

    submit = SubmitField("Create Account")


# ==========================================
# LOGIN FORM
# ==========================================

class LoginForm(FlaskForm):

    email = StringField(
        "Email Address",
        validators=[
            DataRequired(),
            Email()
        ]
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired()
        ]
    )

    remember_me = BooleanField("Remember Me")

    submit = SubmitField("Sign In")


# ==========================================
# TRANSACTION FORM
# ==========================================

class TransactionForm(FlaskForm):

    transaction_type = SelectField(
        "Transaction Type",
        choices=[
            SelectChoice("income", "Income"),
            SelectChoice("expense", "Expense")
        ],
        default="expense",
        validators=[
            DataRequired()
        ]
    )

    amount = DecimalField(
        "Amount",
        places=2,
        validators=[
            DataRequired(),
            NumberRange(
                min=Decimal("0.01"),
                max=Decimal("9999999999.99")
            )
        ]
    )

    category = SelectField(
        "Category",
        choices=[
            SelectChoice("Salary", "Salary"),
            SelectChoice("Business", "Business"),
            SelectChoice("Investment", "Investment"),
            SelectChoice("Food", "Food"),
            SelectChoice("Shopping", "Shopping"),
            SelectChoice("Travel", "Travel"),
            SelectChoice("Bills", "Bills"),
            SelectChoice("Health", "Health"),
            SelectChoice("Entertainment", "Entertainment"),
            SelectChoice("Education", "Education"),
            SelectChoice("Other", "Other")
        ],
        validators=[
            DataRequired()
        ]
    )

    transaction_date = DateField(
        "Transaction Date",
        format="%Y-%m-%d",
        default=date.today,
        validators=[
            DataRequired()
        ]
    )

    description = TextAreaField(
        "Description",
        validators=[
            Optional(),
            Length(max=120)
        ]
    )

    submit = SubmitField("Save Transaction")


# ==========================================
# BUDGET FORM
# ==========================================

class BudgetForm(FlaskForm):

    category = SelectField(
        "Category",
        choices=[
            SelectChoice("Food", "Food"),
            SelectChoice("Shopping", "Shopping"),
            SelectChoice("Travel", "Travel"),
            SelectChoice("Bills", "Bills"),
            SelectChoice("Health", "Health"),
            SelectChoice("Entertainment", "Entertainment"),
            SelectChoice("Education", "Education"),
            SelectChoice("Other", "Other")
        ],
        validators=[
            DataRequired()
        ]
    )

    monthly_limit = DecimalField(
        "Monthly Budget Limit",
        places=2,
        validators=[
            DataRequired(),
            NumberRange(
                min=Decimal("0.01"),
                max=Decimal("9999999999.99")
            )
        ]
    )

    month = SelectField(
        "Month",
        choices=[
            SelectChoice(str(i), name)
            for i, name in enumerate(
                [
                    "January",
                    "February",
                    "March",
                    "April",
                    "May",
                    "June",
                    "July",
                    "August",
                    "September",
                    "October",
                    "November",
                    "December"
                ],
                start=1
            )
        ],
        default=str(date.today().month),
        validators=[
            DataRequired()
        ]
    )

    year = SelectField(
        "Year",
        choices=[
            SelectChoice(str(y), str(y))
            for y in range(
                date.today().year - 2,
                date.today().year + 4
            )
        ],
        default=str(date.today().year),
        validators=[
            DataRequired()
        ]
    )

    submit = SubmitField("Save Budget")
