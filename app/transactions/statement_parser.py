from datetime import datetime
from decimal import Decimal, InvalidOperation
from io import BytesIO
import re
import unicodedata

from pypdf import PdfReader


# ==========================================
# PARSER SETTINGS
# ==========================================

MAX_PDF_PAGES = 50
MAX_TRANSACTIONS = 2000

DATE_PATTERN = re.compile(
    r"^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    r"\s+\d{1,2},\s+\d{4}$",
    re.IGNORECASE
)

TIME_PATTERN = re.compile(
    r"^\d{1,2}:\d{2}\s*(am|pm)$",
    re.IGNORECASE
)

# IMPORTANT:
# Amount may appear in the middle of a line.
# Example: DEBIT ₹250.00Paid to Merchant
AMOUNT_PATTERN = re.compile(
    r"₹\s*([\d,]+(?:\.\d{1,2})?)"
)

DIRECTION_PATTERN = re.compile(
    r"\b(DEBIT|CREDIT)\b",
    re.IGNORECASE
)

TRANSACTION_ID_PATTERN = re.compile(
    r"^Transaction\s+ID\s+([A-Za-z0-9]+)$",
    re.IGNORECASE
)


# ==========================================
# CUSTOM ERROR
# ==========================================

class StatementParseError(ValueError):
    """Raised when a PhonePe statement cannot be parsed safely."""


# ==========================================
# TEXT CLEANING
# ==========================================

def clean_description(parts: list[str]) -> str:
    """
    Remove emojis and normalize transaction descriptions.
    """

    cleaned_parts = []

    for part in parts:

        characters = []

        for character in part:

            if unicodedata.category(character).startswith("S"):
                continue

            if character == "\ufe0f":
                continue

            if unicodedata.category(character) == "Cc":
                continue

            characters.append(character)

        value = "".join(characters)

        value = re.sub(
            r"\s+",
            " ",
            value
        ).strip(" \t-–—")

        if value:
            cleaned_parts.append(value)

    return re.sub(
        r"\s+",
        " ",
        " ".join(cleaned_parts)
    ).strip()


# ==========================================
# DATE PARSING
# ==========================================

def parse_transaction_date(value: str):

    try:

        return datetime.strptime(
            value,
            "%b %d, %Y"
        ).date()

    except ValueError as exc:

        raise StatementParseError(
            "A transaction contains an invalid date."
        ) from exc


# ==========================================
# SINGLE TRANSACTION PARSING
# ==========================================

def parse_single_transaction(
    lines: list[str],
    start_index: int,
    id_index: int,
    transaction_id: str
):
    """
    Extract one PhonePe transaction.

    Supports:
    - Date on a separate line.
    - Time on a separate line.
    - DEBIT/CREDIT and amount on the same line.
    - Description before or after the amount.
    - Description on continuation lines.
    """

    chunk = lines[start_index:id_index + 1]

    # --------------------------------------
    # Find transaction date
    # --------------------------------------

    date_positions = [
        index
        for index, line in enumerate(chunk)
        if DATE_PATTERN.fullmatch(line)
    ]

    if not date_positions:

        raise StatementParseError(
            f"Could not find date for transaction {transaction_id}."
        )

    date_position = date_positions[-1]

    record = chunk[date_position:]

    date_value = record[0]

    # --------------------------------------
    # Find transaction time
    # --------------------------------------

    time_value = next(
        (
            line
            for line in record
            if TIME_PATTERN.fullmatch(line)
        ),
        None
    )

    if not time_value:

        raise StatementParseError(
            f"Could not find time for transaction {transaction_id}."
        )

    # --------------------------------------
    # Find amount
    # --------------------------------------

    amount_locations = []

    for line_index, line in enumerate(record):

        for match in AMOUNT_PATTERN.finditer(line):

            amount_locations.append(
                (line_index, line, match)
            )

    if len(amount_locations) != 1:

        raise StatementParseError(
            f"Could not uniquely identify amount "
            f"for transaction {transaction_id}."
        )

    amount_position, amount_line, amount_match = (
        amount_locations[0]
    )

    # --------------------------------------
    # Find DEBIT / CREDIT direction
    # --------------------------------------

    # First check whether direction appears on
    # the same line as the amount.

    inline_direction = DIRECTION_PATTERN.search(
        amount_line
    )

    if inline_direction:

        direction = inline_direction.group(1).lower()

    else:

        # Some statement formats may put direction
        # on a separate line.

        standalone_directions = [
            line.strip().lower()
            for line in record
            if line.strip().upper() in ("DEBIT", "CREDIT")
        ]

        if len(standalone_directions) != 1:

            raise StatementParseError(
                f"Could not identify transaction direction "
                f"for {transaction_id}."
            )

        direction = standalone_directions[0]

    # --------------------------------------
    # Parse amount safely using Decimal
    # --------------------------------------

    try:

        amount = Decimal(
            amount_match.group(1).replace(",", "")
        )

    except InvalidOperation as exc:

        raise StatementParseError(
            f"Invalid amount in transaction {transaction_id}."
        ) from exc

    if amount <= 0:

        raise StatementParseError(
            f"Invalid amount in transaction {transaction_id}."
        )

    if amount.as_tuple().exponent < -2:

        raise StatementParseError(
            f"Unsupported decimal precision in {transaction_id}."
        )

    # --------------------------------------
    # Extract description
    # --------------------------------------

    metadata_pattern = re.compile(
        r"^(UTR|UPI\s*(REF|REFERENCE)|BANK\s*REFERENCE|"
        r"REFERENCE\s*(NO|NUMBER)|TRANSACTION\s*ID)\b",
        re.IGNORECASE
    )

    description_parts = []

    for line in record:

        # Ignore date line.
        if DATE_PATTERN.fullmatch(line):
            continue

        # Ignore time line.
        if TIME_PATTERN.fullmatch(line):
            continue

        # Ignore transaction metadata.
        if metadata_pattern.search(line):
            continue

        # Remove amount and direction from the line.
        description_line = AMOUNT_PATTERN.sub(
            " ",
            line
        )

        description_line = DIRECTION_PATTERN.sub(
            " ",
            description_line
        )

        description_line = re.sub(
            r"\s+",
            " ",
            description_line
        ).strip(" \t:-–—")

        if description_line:

            description_parts.append(
                description_line
            )

    description = clean_description(
        description_parts
    )

    if not description:

        raise StatementParseError(
            f"Transaction {transaction_id} has no description."
        )

    # --------------------------------------
    # Parse transaction date and time
    # --------------------------------------

    transaction_date = parse_transaction_date(
        date_value
    )

    try:

        transaction_time = datetime.strptime(
            time_value.lower().replace(" ", ""),
            "%I:%M%p"
        ).time()

    except ValueError as exc:

        raise StatementParseError(
            f"Invalid time in transaction {transaction_id}."
        ) from exc

    # --------------------------------------
    # Return extracted transaction
    # --------------------------------------

    return {

        "external_transaction_id": transaction_id,

        "transaction_date": transaction_date,

        "transaction_time": transaction_time,

        "direction": direction,

        "transaction_type": (
            "expense"
            if direction == "debit"
            else "income"
        ),

        "amount": amount,

        "description": description[:160],

    }


# ==========================================
# PHONEPE PDF EXTRACTION
# ==========================================

def extract_phonepe_transactions(pdf_bytes: bytes) -> list[dict]:
    """
    Extract transactions from a text-based PhonePe PDF.

    No OCR or external AI service is used.
    """

    if not pdf_bytes:

        raise StatementParseError(
            "The uploaded PDF is empty."
        )

    try:

        reader = PdfReader(
            BytesIO(pdf_bytes),
            strict=False
        )

    except Exception as exc:

        raise StatementParseError(
            "The uploaded file is not a valid readable PDF."
        ) from exc

    # --------------------------------------
    # Check PDF encryption
    # --------------------------------------

    if reader.is_encrypted:

        raise StatementParseError(
            "Password-protected PDFs are not supported. "
            "Upload an unlocked statement PDF."
        )

    # --------------------------------------
    # Check page count
    # --------------------------------------

    if not 1 <= len(reader.pages) <= MAX_PDF_PAGES:

        raise StatementParseError(
            f"The statement must contain between "
            f"1 and {MAX_PDF_PAGES} pages."
        )

    # --------------------------------------
    # Extract text from all pages
    # --------------------------------------

    page_texts = []

    for page in reader.pages:

        try:

            page_texts.append(
                page.extract_text() or ""
            )

        except Exception as exc:

            raise StatementParseError(
                "Could not read text from one of the PDF pages."
            ) from exc

    full_text = "\n".join(page_texts)

    # --------------------------------------
    # Verify PhonePe statement
    # --------------------------------------

    if (
        "Transaction Statement" not in full_text[:1500]
        or "Transaction ID" not in full_text
    ):

        raise StatementParseError(
            "This does not look like a supported PhonePe "
            "transaction statement."
        )

    # --------------------------------------
    # Normalize extracted lines
    # --------------------------------------

    lines = [
        line.strip()
        for line in full_text.splitlines()
        if line.strip()
    ]

    # --------------------------------------
    # Find transaction IDs
    # --------------------------------------

    id_matches = []

    for index, line in enumerate(lines):

        match = TRANSACTION_ID_PATTERN.fullmatch(
            line
        )

        if match:

            id_matches.append(
                (index, match.group(1))
            )

    if not id_matches:

        raise StatementParseError(
            "No transactions were found in this PhonePe PDF."
        )

    # --------------------------------------
    # Parse each transaction
    # --------------------------------------

    transactions = []

    seen_ids = set()

    previous_id_line = -1

    for id_index, transaction_id in id_matches:

        # Internal duplicate check.
        if transaction_id in seen_ids:

            raise StatementParseError(
                "Duplicate Transaction IDs were found "
                "inside the PDF. Import stopped for safety."
            )

        transaction = parse_single_transaction(
            lines=lines,
            start_index=previous_id_line + 1,
            id_index=id_index,
            transaction_id=transaction_id
        )

        transactions.append(
            transaction
        )

        seen_ids.add(
            transaction_id
        )

        previous_id_line = id_index

    # --------------------------------------
    # Maximum transaction limit
    # --------------------------------------

    if len(transactions) > MAX_TRANSACTIONS:

        raise StatementParseError(
            "The statement contains too many transactions."
        )

    return transactions


# ==========================================
# AUTOMATIC CATEGORY SUGGESTION
# ==========================================

def categorize_phonepe_transaction(
    description: str,
    direction: str
):
    """
    Rule-based category suggestion.

    Returns:
        category
        needs_review
        is_transfer
        selected
    """

    text = description.casefold()

    # --------------------------------------
    # TRANSFER DETECTION FIRST
    # --------------------------------------

    # Must run before credit detection.
    # A credit can also be a transfer.

    transfer_terms = (
        "transfer to ",
        "transfer from ",
        "self transfer",
        "account transfer",
        "bank transfer",
        "fund transfer"
    )

    if any(term in text for term in transfer_terms):

        return (
            "Other",
            True,
            True,
            False
        )

    # --------------------------------------
    # CREDIT TRANSACTIONS
    # --------------------------------------

    # Credits may be salary, refunds,
    # reimbursements or transfers.

    if direction == "credit":

        return (
            "Other",
            True,
            False,
            False
        )

    # --------------------------------------
    # EXPENSE CATEGORY RULES
    # --------------------------------------

    category_rules = {

        "Food": (
            "restaurant",
            "cafe",
            "coffee",
            "chaha",
            "tea",
            "vadapav",
            "bhel",
            "pizza",
            "burger",
            "farsan",
            "bakery",
            "ice cream",
            "super market",
            "super shop",
            "grocery",
            "dugdhalay",
            "idli",
            "kachori",
            "food",
            "hotel",
            "veg",
            "sweet"
        ),

        "Health": (
            "medical",
            "pharmacy",
            "hospital",
            "clinic",
            "chemist",
            "healthcare"
        ),

        "Travel": (
            "petrol",
            "petroleum",
            "fuel",
            "uber",
            "ola",
            "ncmc",
            "metro card",
            "bus ticket",
            "railway"
        ),

        "Shopping": (
            "zudio",
            "amazon",
            "flipkart",
            "clothing",
            "mall",
            "fashion"
        ),

        "Bills": (
            "mobile recharge",
            "recharged",
            "tata play",
            "electricity",
            "broadband",
            "postpaid",
            "jio prepaid"
        ),

        "Entertainment": (
            "jiosaavn",
            "movie ticket",
            "cinema",
            "netflix",
            "spotify"
        ),

        "Education": (
            "school fee",
            "college fee",
            "tuition",
            "course fee",
            "education"
        ),

    }

    for category, keywords in category_rules.items():

        if any(keyword in text for keyword in keywords):

            return (
                category,
                False,
                False,
                True
            )

    # --------------------------------------
    # UNKNOWN MERCHANT
    # --------------------------------------

    return (
        "Other",
        True,
        False,
        False
    )

    # --------------------------------------
    # Credits require review
    # --------------------------------------

    if direction == "credit":

        return (
            "Other",
            True,
            False,
            True
        )

    # --------------------------------------
    # Transfer detection
    # --------------------------------------

    transfer_terms = (
        "transfer to ",
        "transfer from ",
        "self transfer",
        "account transfer",
        "bank transfer",
        "fund transfer"
    )

    if any(
        term in text
        for term in transfer_terms
    ):

        return (
            "Other",
            True,
            True,
            False
        )

    # --------------------------------------
    # Expense category rules
    # --------------------------------------

    category_rules = {

        "Food": (
            "restaurant",
            "cafe",
            "coffee",
            "chaha",
            "tea",
            "vadapav",
            "bhel",
            "pizza",
            "burger",
            "farsan",
            "bakery",
            "ice cream",
            "super market",
            "super shop",
            "grocery",
            "dugdhalay",
            "idli",
            "kachori",
            "food",
            "hotel",
            "veg",
            "sweet"
        ),

        "Health": (
            "medical",
            "pharmacy",
            "hospital",
            "clinic",
            "chemist",
            "healthcare"
        ),

        "Travel": (
            "petrol",
            "petroleum",
            "fuel",
            "uber",
            "ola",
            "ncmc",
            "metro card",
            "bus ticket",
            "railway"
        ),

        "Shopping": (
            "zudio",
            "amazon",
            "flipkart",
            "clothing",
            "mall",
            "fashion"
        ),

        "Bills": (
            "mobile recharge",
            "recharged",
            "tata play",
            "electricity",
            "broadband",
            "postpaid",
            "jio prepaid"
        ),

        "Entertainment": (
            "jiosaavn",
            "movie ticket",
            "cinema",
            "netflix",
            "spotify"
        ),

        "Education": (
            "school fee",
            "college fee",
            "tuition",
            "course fee",
            "education"
        ),

    }

    for category, keywords in category_rules.items():

        if any(
            keyword in text
            for keyword in keywords
        ):

            return (
                category,
                False,
                False,
                True
            )

    # --------------------------------------
    # Unknown merchant
    # --------------------------------------

    return (
        "Other",
        True,
        False,
        True
    )