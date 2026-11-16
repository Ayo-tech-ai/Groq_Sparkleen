from datetime import datetime, timezone, timedelta
from core.database import get_connection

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

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM dropoff_records WHERE invoice_number LIKE %s",
                (f"SC-{date_part}-%",)
            )
            count_today = cursor.fetchone()["count"]

    next_seq = count_today + 1
    return f"SC-{date_part}-{next_seq:03d}"


def generate_payment_receipt_number():
    """Generates the next payment receipt number for today in
    PAY-YYYYMMDD-NNN format."""
    date_part = datetime.now(WAT).strftime("%Y%m%d")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM payments "
                "WHERE payment_receipt_number LIKE %s",
                (f"PAY-{date_part}-%",)
            )
            count_today = cursor.fetchone()["count"]

    next_seq = count_today + 1
    return f"PAY-{date_part}-{next_seq:03d}"


def generate_expense_id():
    """Generates the next expense ID for today in EXP-YYYYMMDD-NNN
    format."""
    date_part = datetime.now(WAT).strftime("%Y%m%d")

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS count FROM expenses "
                "WHERE expense_id LIKE %s",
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
