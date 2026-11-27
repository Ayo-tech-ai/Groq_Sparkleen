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

    Returns the exact date, weekday, and interpretation.
    """

    if not date_phrase or not date_phrase.strip():
        return {
            "success": False,
            "message": "No collection date was provided."
        }

    phrase = date_phrase.strip().lower()
    today = datetime.now(WAT).date()

    # Handle today's and relative dates.
    if phrase in ("today",):
        target_date = today

    elif phrase in ("tomorrow",):
        target_date = today + timedelta(days=1)

    elif phrase in ("day after tomorrow",):
        target_date = today + timedelta(days=2)

    else:
        # Handle expressions such as "in 3 days".
        days_match = re.fullmatch(r"in\s+(\d+)\s+days?", phrase)

        if days_match:
            target_date = today + timedelta(
                days=int(days_match.group(1))
            )

        else:
            # Handle explicit ISO dates.
            try:
                target_date = datetime.strptime(
                    phrase, "%Y-%m-%d"
                ).date()

            except ValueError:
                # Handle DD/MM/YYYY and DD-MM-YYYY.
                target_date = None

                for date_format in ("%d/%m/%Y", "%d-%m-%Y"):
                    try:
                        target_date = datetime.strptime(
                            phrase, date_format
                        ).date()
                        break
                    except ValueError:
                        continue

                if target_date is None:
                    # Resolve weekday names.
                    weekdays = {
                        "monday": 0,
                        "tuesday": 1,
                        "wednesday": 2,
                        "thursday": 3,
                        "friday": 4,
                        "saturday": 5,
                        "sunday": 6,
                    }

                    weekday_match = re.search(
                        r"\b(monday|tuesday|wednesday|thursday|"
                        r"friday|saturday|sunday)\b",
                        phrase
                    )

                    if not weekday_match:
                        return {
                            "success": False,
                            "message": (
                                "I could not resolve that date. "
                                "Please provide a specific date."
                            )
                        }

                    weekday_name = weekday_match.group(1)
                    target_weekday = weekdays[weekday_name]

                    days_ahead = (
                        target_weekday - today.weekday()
                    ) % 7

                    # "Next Sunday" on a Sunday means the following week.
                    if days_ahead == 0 and "next" in phrase:
                        days_ahead = 7

                    target_date = today + timedelta(
                        days=days_ahead
                    )

    return {
        "success": True,
        "date": target_date.isoformat(),
        "weekday": target_date.strftime("%A"),
        "original_phrase": date_phrase,
        }
