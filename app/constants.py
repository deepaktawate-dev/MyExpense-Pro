# ==========================================
# CATEGORY ICONS
#
# Maps each transaction category to a display
# icon (emoji) used throughout the UI.
# ==========================================

CATEGORY_ICONS = {
    "Salary": "💰",
    "Business": "💼",
    "Investment": "📈",
    "Food": "🍔",
    "Shopping": "🛍️",
    "Travel": "✈️",
    "Bills": "🧾",
    "Health": "🏥",
    "Entertainment": "🎬",
    "Education": "📚",
    "Other": "📌",
}

DEFAULT_CATEGORY_ICON = "📌"


def category_icon(category):
    """Return the display icon for a transaction category."""
    return CATEGORY_ICONS.get(category, DEFAULT_CATEGORY_ICON)
