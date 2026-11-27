from datetime import datetime, timezone, timedelta
from core.database import get_connection
import re

WAT = timezone(timedelta(hours=1))


def now_wat_str():
    """Returns current WAT (UTC+1) time as 'YYYY-MM-DD HH:MM:SS'."""
    return datetime.now(WAT).strftime("%Y-%m-%d %H:%M:%S")


def today_wat_date():
    """Returns current WAT date as 'YYYY-MM-DD'."""
    return datetime.now(WAT).strftime("%Y-%m-%d")


def generate_invoice_number():
    """Generates the next invoice number for today in SC-YYYYMMDD-NNN format."""
    date_part = datetime.now(WAT).strftime("%Y%m%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM dropoff_records "
            "WHERE invoice_number LIKE ?",
            (f"SC-{date_part}-%",)
        )
        count_today = cursor.fetchone()["count"]

    next_seq = count_today + 1
    return f"SC-{date_part}-{next_seq:03d}"


def generate_payment_receipt_number():
    """Generates the next payment receipt number for today in
    PAY-YYYYMMDD-NNN format."""
    date_part = datetime.now(WAT).strftime("%Y%m%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM payments "
            "WHERE payment_receipt_number LIKE ?",
            (f"PAY-{date_part}-%",)
        )
        count_today = cursor.fetchone()["count"]

    next_seq = count_today + 1
    return f"PAY-{date_part}-{next_seq:03d}"


def generate_expense_id():
    """Generates the next expense ID for today in EXP-YYYYMMDD-NNN
    format."""
    date_part = datetime.now(WAT).strftime("%Y%m%d")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) AS count FROM expenses "
            "WHERE expense_id LIKE ?",
            (f"EXP-{date_part}-%",)
        )
        count_today = cursor.fetchone()["count"]

    next_seq = count_today + 1
    return f"EXP-{date_part}-{next_seq:03d}"


def _to_int(value, field_name):
    """Safely converts a value to int, tolerating string input from the model."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in ("", "null", "none"):
            return None
        try:
            return int(float(cleaned))
        except ValueError:
            raise ValueError(f"Could not interpret '{value}' as a whole number for {field_name}.")
    return int(value)


def _to_float(value, field_name):
    """Safely converts a value to float, same tolerance as _to_int."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip().lower()
        if cleaned in ("", "null", "none"):
            return None
        try:
            return float(cleaned)
        except ValueError:
            raise ValueError(f"Could not interpret '{value}' as a number for {field_name}.")
    return float(value)


def resolve_collection_date(date_phrase: str) -> dict:
    """
    Resolve a natural-language collection date using West Africa Time.

    Supported phrase classes:
      - relative:     "today", "tomorrow", "day after tomorrow",
                      "in N days"
      - explicit ISO: "2026-12-05"
      - slash-dash:   "05/12/2026", "05-12-2026"
      - month-name, day first:
                      "5 December", "5 Dec", "5th December",
                      "5th Dec", "5 December 2026",
                      "5th December 2026"
      - month-name, month first:
                      "December 5", "Dec 5", "December 5th",
                      "December 5, 2026"
      - bare weekday: "Saturday"
      - "this" weekday: "this Saturday", "this coming Saturday"

    Explicitly rejected (returns success=False so the agent can ask
    the owner to clarify):
      - any phrase containing "next" (e.g. "next Saturday") — this is
        deliberate: "next X" is ambiguous, so the owner types the
        date instead.
      - unsupported phrases like "this weekend", "in two weeks",
        "first Sunday of next month".
      - any resolved date earlier than today (WAT).

    Returns a dict with:
        success         bool
        date            "YYYY-MM-DD"        (only if success)
        weekday         "Saturday"          (only if success)
        original_phrase the input as given
        interpretation  "relative" | "explicit" | "month_name" |
                        "weekday" | "error"
        message         reason              (only if failure)
    """

    if not date_phrase or not date_phrase.strip():
        return {
            "success": False,
            "original_phrase": date_phrase,
            "interpretation": "error",
            "message": "No collection date was provided.",
        }

    original = date_phrase
    phrase = date_phrase.strip().lower()
    today = datetime.now(WAT).date()

    # ---------- Reject any "next ..." phrase outright ----------
    if re.search(r"\bnext\b", phrase):
        return {
            "success": False,
            "original_phrase": original,
            "interpretation": "error",
            "message": (
                "I don't handle 'next <weekday>' phrases. Please give "
                "me a specific date (e.g. '5 December' or "
                "'2026-12-05') or use 'this <weekday>'."
            ),
        }

    target_date = None
    interpretation = None

    # ---------- Relative phrases ----------
    if phrase == "today":
        target_date = today
        interpretation = "relative"
    elif phrase == "tomorrow":
        target_date = today + timedelta(days=1)
        interpretation = "relative"
    elif phrase == "day after tomorrow":
        target_date = today + timedelta(days=2)
        interpretation = "relative"
    else:
        days_match = re.fullmatch(r"in\s+(\d+)\s+days?", phrase)
        if days_match:
            target_date = today + timedelta(days=int(days_match.group(1)))
            interpretation = "relative"

    # ---------- Explicit dates ----------
    if target_date is None:
        try:
            target_date = datetime.strptime(phrase, "%Y-%m-%d").date()
            interpretation = "explicit"
        except ValueError:
            pass

    if target_date is None:
        for fmt in ("%d/%m/%Y", "%d-%m-%Y"):
            try:
                target_date = datetime.strptime(phrase, fmt).date()
                interpretation = "explicit"
                break
            except ValueError:
                continue

    # ---------- Month-name phrases ----------
    if target_date is None:
        target_date, interpretation = _parse_month_name_date(phrase, today)

    # ---------- Weekday phrases (bare or "this") ----------
    if target_date is None:
        weekday_match = re.fullmatch(
            r"(?:this\s+(?:coming\s+)?)?"
            r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
            phrase,
        )
        if weekday_match:
            weekdays = {
                "monday": 0,
                "tuesday": 1,
                "wednesday": 2,
                "thursday": 3,
                "friday": 4,
                "saturday": 5,
                "sunday": 6,
            }
            target_weekday = weekdays[weekday_match.group(1)]
            days_ahead = (target_weekday - today.weekday()) % 7
            target_date = today + timedelta(days=days_ahead)
            interpretation = "weekday"

    # ---------- Nothing matched ----------
    if target_date is None:
        return {
            "success": False,
            "original_phrase": original,
            "interpretation": "error",
            "message": (
                f"I couldn't interpret '{original}'. Please give me a "
                "specific date (e.g. '5 December' or '2026-12-05') "
                "or a weekday ('this Saturday')."
            ),
        }

    # ---------- Past-date guard ----------
    if target_date < today:
        return {
            "success": False,
            "original_phrase": original,
            "interpretation": "error",
            "message": (
                f"That date ({target_date.isoformat()}) is in the past. "
                "If you meant next year, please say the year explicitly."
            ),
        }

    return {
        "success": True,
        "date": target_date.isoformat(),
        "weekday": target_date.strftime("%A"),
        "original_phrase": original,
        "interpretation": interpretation,
    }


_MONTH_NAMES = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}


def _parse_month_name_date(phrase: str, today):
    """
    Internal helper for resolve_collection_date. Parses month-name
    phrases like "5 December", "5th Dec 2026", "December 5",
    "December 5, 2026". Returns (date_or_None, interpretation_or_None).
    Year defaults to today.year when omitted.
    """
    # Day first: "5 December", "5th Dec", "5 December 2026"
    day_first = re.fullmatch(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)(?:\s+(\d{4}))?",
        phrase,
    )
    # Month first: "December 5", "Dec 5th", "December 5, 2026"
    month_first = re.fullmatch(
        r"([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?",
        phrase,
    )

    match = None
    day = None
    month = None
    year = None

    if day_first:
        day = int(day_first.group(1))
        month = _MONTH_NAMES.get(day_first.group(2))
        year = int(day_first.group(3)) if day_first.group(3) else today.year
    elif month_first:
        month = _MONTH_NAMES.get(month_first.group(1))
        day = int(month_first.group(2))
        year = int(month_first.group(3)) if month_first.group(3) else today.year

    if day is None or month is None:
        return None, None

    try:
        return datetime(year, month, day).date(), "month_name"
    except ValueError:
        return None, None
