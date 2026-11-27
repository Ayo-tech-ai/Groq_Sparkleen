"""
TEMPORARY diagnostic page — date resolver verification.

Tests core.helpers.resolve_collection_date against a known phrase
table, and displays the latest drop-off records so we can verify
the collection_date column after a live chat test.

DELETE THIS FILE after Step C passes.
"""

import os
from datetime import datetime, timezone, timedelta

import streamlit as st

from core.helpers import resolve_collection_date, WAT
from core.database import get_connection, init_db


st.set_page_config(
    page_title="Date Resolver Test",
    page_icon="🧪",
    layout="wide",
)


init_db()

today_wat = datetime.now(WAT).date()
st.title("🧪 Date Resolver — Verification")
st.caption(
    f"Today (WAT): **{today_wat.isoformat()}** "
    f"({today_wat.strftime('%A')}) — "
    f"UTC now: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')}"
)

# ---------- Test table ----------
# Each entry: (input phrase, expected_date_iso_or_None, expected_success)
# expected_date is computed relative to today so the test stays
# valid on any day.

from datetime import timedelta as _td

def _next_weekday_from(today, target_idx, skip_week=False):
    days_ahead = (target_idx - today.weekday()) % 7
    if skip_week:
        days_ahead += 7
    return (today + _td(days=days_ahead)).isoformat()


SAT = 5
SUN = 6
MON = 0
TUE = 1

TEST_CASES = [
    # --- relative ---
    ("today",                  today_wat.isoformat(),                        True),
    ("tomorrow",               (today_wat + _td(days=1)).isoformat(),        True),
    ("day after tomorrow",     (today_wat + _td(days=2)).isoformat(),        True),
    ("in 3 days",              (today_wat + _td(days=3)).isoformat(),        True),
    ("In 5 days",              (today_wat + _td(days=5)).isoformat(),        True),

    # --- explicit ISO (future) ---
    ("2026-12-05",             "2026-12-05",                                 True),
    ("2027-01-15",             "2027-01-15",                                 True),

    # --- slash / dash ---
    ("05/12/2026",             "2026-12-05",                                 True),
    ("05-12-2026",             "2026-12-05",                                 True),
    ("5/12/2026",              "2026-12-05",                                 True),

    # --- month-name, day first ---
    ("5 December",             "2026-12-05",                                 True),
    ("5 Dec",                  "2026-12-05",                                 True),
    ("5th December",           "2026-12-05",                                 True),
    ("5th Dec",                "2026-12-05",                                 True),
    ("5 December 2026",        "2026-12-05",                                 True),
    ("5th December 2026",      "2026-12-05",                                 True),
    ("5 DECEMBER",             "2026-12-05",                                 True),

    # --- month-name, month first ---
    ("December 5",             "2026-12-05",                                 True),
    ("Dec 5",                  "2026-12-05",                                 True),
    ("December 5th",           "2026-12-05",                                 True),
    ("December 5, 2026",       "2026-12-05",                                 True),
    ("Dec 5, 2026",            "2026-12-05",                                 True),

    # --- weekday, bare ---
    ("Saturday",               _next_weekday_from(today_wat, SAT),           True),
    ("sunday",                 _next_weekday_from(today_wat, SUN),           True),
    ("Monday",                 _next_weekday_from(today_wat, MON),           True),
    ("Tuesday",                _next_weekday_from(today_wat, TUE),           True),

    # --- weekday, "this" / "this coming" ---
    ("this Saturday",          _next_weekday_from(today_wat, SAT),           True),
    ("this coming Sunday",     _next_weekday_from(today_wat, SUN),           True),
    ("This Coming Sunday",     _next_weekday_from(today_wat, SUN),           True),
    ("this Monday",            _next_weekday_from(today_wat, MON),           True),

    # --- rejections: "next ..." ---
    ("next Saturday",          None,                                         False),
    ("next Monday",            None,                                         False),
    ("Next Sunday",            None,                                         False),

    # --- rejections: unsupported phrases ---
    ("this weekend",           None,                                         False),
    ("in two weeks",           None,                                         False),
    ("first Sunday of next month", None,                                     False),
    ("the 30th",               None,                                         False),
    ("",                       None,                                         False),
    ("   ",                    None,                                         False),
    ("banana",                 None,                                         False),

    # --- rejections: past dates ---
    ("2020-01-01",             None,                                         False),
    ("01/01/2020",             None,                                         False),
    ("1 January 2020",         None,                                         False),
]


# ---------- Run and display ----------

st.subheader("Phrase table")

rows = []
passed = 0
failed = 0

for phrase, expected_date, expected_success in TEST_CASES:
    result = resolve_collection_date(phrase)

    actual_success = result.get("success", False)
    actual_date = result.get("date")
    interpretation = result.get("interpretation", "-")
    message = result.get("message", "")

    ok = (
        actual_success == expected_success
        and (actual_date == expected_date if expected_success else True)
    )

    if ok:
        passed += 1
    else:
        failed += 1

    rows.append({
        "PASS": "✅" if ok else "❌",
        "Input": phrase if phrase.strip() else "(empty)",
        "Expect success": expected_success,
        "Got success": actual_success,
        "Expected date": expected_date or "—",
        "Got date": actual_date or "—",
        "Interpretation": interpretation,
        "Message": message,
    })

import pandas as pd
df = pd.DataFrame(rows)

st.markdown(
    f"**{passed} passed / {failed} failed / {len(TEST_CASES)} total**"
)

# Show only failures by default; toggle to show all.
show_all = st.toggle("Show all rows (not just failures)", value=False)
if show_all:
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    failures = df[df["PASS"] == "❌"]
    if failures.empty:
        st.success("All test cases passed 🎉")
    else:
        st.dataframe(failures, use_container_width=True, hide_index=True)


# ---------- DB preview ----------

st.subheader("Latest drop-off records in demo.db")
st.caption(
    "After a live chat test in Step C, check here that the "
    "collection_date column shows the expected YYYY-MM-DD value."
)

try:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT invoice_number, customer_name, "
            "dropoff_date, collection_date, balance "
            "FROM dropoff_records ORDER BY id DESC LIMIT 10"
        )
        db_rows = [dict(r) for r in cur.fetchall()]
    if db_rows:
        st.dataframe(pd.DataFrame(db_rows), use_container_width=True, hide_index=True)
    else:
        st.info("No drop-off records yet.")
except Exception as e:
    st.error(f"DB read failed: {e}")


# ---------- Payment rows preview ----------

st.subheader("Latest payment records in demo.db")
st.caption("Sanity check that paid_on is stored as expected.")

try:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT payment_receipt_number, invoice_number, amount, paid_on "
            "FROM payments ORDER BY id DESC LIMIT 10"
        )
        pay_rows = [dict(r) for r in cur.fetchall()]
    if pay_rows:
        st.dataframe(pd.DataFrame(pay_rows), use_container_width=True, hide_index=True)
    else:
        st.info("No payment records yet.")
except Exception as e:
    st.error(f"DB read failed: {e}")


# ---------- Danger zone ----------

st.subheader("Danger zone")
st.caption(
    "Wipe the demo DB before a clean Step C end-to-end test. "
    "This deletes all dropoff_records, payments, and expenses."
)

confirm = st.text_input(
    "Type WIPE to enable the wipe button:",
    value="",
    key="wipe_confirm",
)

if st.button(
    "🗑 Wipe demo DB",
    disabled=(confirm.strip() != "WIPE"),
    type="secondary",
):
    try:
        with get_connection() as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM payments")
            cur.execute("DELETE FROM dropoff_records")
            cur.execute("DELETE FROM expenses")
            conn.commit()
        st.success("Demo DB wiped. Reload the page to see empty tables.")
    except Exception as e:
        st.error(f"Wipe failed: {e}")
