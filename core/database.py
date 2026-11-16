import os
import sqlite3

# SQLite database file lives in the data/ directory.
# On Streamlit Cloud this directory is ephemeral — the DB resets on
# redeploy. That's acceptable for this demo.
_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data"
)
os.makedirs(_DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(_DATA_DIR, "demo.db")

# Kept for receipt PDF storage location.
DATA_DIR = _DATA_DIR


def get_connection():
    """Opens a fresh SQLite connection with dict-like rows.

    check_same_thread=False is required because Streamlit may call
    this from different threads. A new connection per call is simple
    and safe for a demo.
    """
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Creates the dropoff_records, payments, and expenses tables
    if they don't already exist."""
    with get_connection() as conn:
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS dropoff_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number TEXT UNIQUE NOT NULL,
                customer_name TEXT NOT NULL,
                items TEXT NOT NULL,
                total_units INTEGER NOT NULL,
                total_amount REAL NOT NULL,
                payment_status TEXT NOT NULL,
                amount_paid REAL NOT NULL,
                balance REAL NOT NULL,
                service_type TEXT,
                dropoff_date TEXT NOT NULL,
                collection_date TEXT,
                late_fee_applied INTEGER DEFAULT 0,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                payment_receipt_number TEXT UNIQUE NOT NULL,
                invoice_number TEXT NOT NULL
                    REFERENCES dropoff_records(invoice_number),
                customer_name TEXT NOT NULL,
                amount REAL NOT NULL,
                paid_on TEXT NOT NULL,
                method TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                expense_id TEXT UNIQUE NOT NULL,
                description TEXT NOT NULL,
                amount REAL NOT NULL,
                spent_on TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        conn.commit()
