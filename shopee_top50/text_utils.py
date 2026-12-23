"""Timestamps and text cleanup shared by every module."""

from datetime import datetime


# ==========================================================
# 2. DATE AND TIME
# ==========================================================

def now():

    return datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )


# ==========================================================
# 3. CLEAN TEXT
# ==========================================================

def clean_text(value):

    if value is None:
        return ""

    if isinstance(value, dict):

        return clean_text(
            value.get("name", "")
        )

    if isinstance(value, list):

        return " > ".join(
            text
            for item in value
            if (text := clean_text(item))
        )

    return str(value).strip()
