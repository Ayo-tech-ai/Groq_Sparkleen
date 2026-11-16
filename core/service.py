#import json
#from datetime import date, datetime
#from core.database import get_connection
#from core.helpers import now_wat_str, today_wat_date, generate_invoice_number

import json
from datetime import date, datetime
from core.database import get_connection
from core.helpers import (
    now_wat_str,
    today_wat_date,
    generate_invoice_number,
    generate_payment_receipt_number,
    generate_expense_id,
)
from core.payment_receipt import generate_payment_receipt


def _serialize_record(record):
    """Converts date/datetime fields to ISO strings so results are
    JSON-safe. Leaves None alone and passes strings through unchanged.

    Touches only the two date columns the dropoff_records table has.
    """
    if not record:
        return record

    for field in ("dropoff_date", "collection_date"):
        value = record.get(field)
        if isinstance(value, (date, datetime)):
            record[field] = value.isoformat()
        # None and str are left as-is
    return record


class RecordKeeperService:

    # ---------------- DROP-OFF RECORDS ----------------

    def create_dropoff_record(self, customer_name, items, amount_paid,
                               service_type=None, collection_date=None):
        """
        items: list of dicts like [{"name": ..., "qty": ..., "amount": ...}, ...]
        amount_paid: total amount the customer paid at drop-off
        """
        total_units = sum(item["qty"] for item in items)
        total_amount = sum(item["amount"] for item in items)
        balance = total_amount - amount_paid

        if amount_paid <= 0:
            payment_status = "none"
        elif balance <= 0:
            payment_status = "full"
        else:
            payment_status = "partial"

        invoice_number = generate_invoice_number()
        dropoff_date = today_wat_date()

        with get_connection() as connection:
            with connection.cursor() as cursor:
                # 1. Insert the drop-off row
                cursor.execute(
                    """
                    INSERT INTO dropoff_records
                    (invoice_number, customer_name, items, total_units, total_amount,
                     payment_status, amount_paid, balance, service_type,
                     dropoff_date, collection_date, late_fee_applied, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (invoice_number, customer_name, json.dumps(items), total_units,
                     total_amount, payment_status, amount_paid, max(balance, 0),
                     service_type, dropoff_date, collection_date,
                     False, now_wat_str())
                )

                # 2. If a payment was made at drop-off, log it in the
                #    payments ledger so "collected" and payment history
                #    are accurate. No PDF is generated here — the
                #    drop-off receipt is the proof for this payment.
                if amount_paid > 0:
                    payment_receipt_number = generate_payment_receipt_number()
                    cursor.execute(
                        """
                        INSERT INTO payments
                        (payment_receipt_number, invoice_number,
                         customer_name, amount, paid_on, method)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (payment_receipt_number, invoice_number,
                         customer_name, amount_paid, dropoff_date,
                         "at drop-off")
                    )

        return _serialize_record({
            "success": True,
            "invoice_number": invoice_number,
            "customer_name": customer_name,
            "items": items,
            "total_units": total_units,
            "total_amount": total_amount,
            "payment_status": payment_status,
            "amount_paid": amount_paid,
            "balance": max(balance, 0),
            "service_type": service_type,
            "dropoff_date": dropoff_date,
            "collection_date": collection_date,
        })

    # ---------------- SEARCH ----------------

    def search_records(self, customer_name=None, invoice_number=None,
                        dropoff_date=None, payment_status=None):
        query = "SELECT * FROM dropoff_records WHERE 1=1"
        params = []

        if customer_name:
            query += " AND LOWER(customer_name) LIKE LOWER(%s)"
            params.append(f"%{customer_name}%")

        if invoice_number:
            query += " AND invoice_number = %s"
            params.append(invoice_number)

        if dropoff_date:
            query += " AND dropoff_date = %s"
            params.append(dropoff_date)

        if payment_status:
            query += " AND payment_status = %s"
            params.append(payment_status)

        query += " ORDER BY created_at DESC"

        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()

        results = []
        for record in rows:
            record = dict(record)
            record["items"] = json.loads(record["items"])
            results.append(_serialize_record(record))

        return results

    def get_record_by_invoice(self, invoice_number):
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT * FROM dropoff_records WHERE invoice_number = %s",
                    (invoice_number,)
                )
                record = cursor.fetchone()

        if not record:
            return None

        record = dict(record)
        record["items"] = json.loads(record["items"])
        return _serialize_record(record)

    def get_all_records(self):
        """Returns all records, most recent first — used for CSV export."""
        return self.search_records()

    # ---------------- ACCOUNTING ----------------
    
    def get_business_summary(self, start_date, end_date):
        """
        Returns a small business dashboard for a period, all dates
        inclusive.

        Money numbers:
        - total_revenue: sum of total_amount for drop-offs whose
          dropoff_date is in the period (billed).
        - total_collected: sum of payments whose paid_on is in the
          period (cash received).
        - total_outstanding: sum of balance for drop-offs whose
          dropoff_date is in the period (still owed on those jobs).
        - total_expenses: sum of expenses whose spent_on is in the
          period.
        - net_income: total_collected - total_expenses.

        Also returns:
        - dropoff_count: number of drop-offs in the period.
        - expense_count: number of expenses in the period.

        start_date and end_date are 'YYYY-MM-DD' strings.
        """
        with get_connection() as connection:
            with connection.cursor() as cursor:
                # Billed + count + outstanding: from dropoff_records
                cursor.execute(
                    """
                    SELECT
                        COALESCE(SUM(total_amount), 0) AS total_revenue,
                        COALESCE(SUM(balance), 0) AS total_outstanding,
                        COUNT(*) AS dropoff_count
                    FROM dropoff_records
                    WHERE dropoff_date BETWEEN %s AND %s
                    """,
                    (start_date, end_date)
                )
                billed_row = cursor.fetchone()

                # Collected: from payments, filtered by paid_on
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0) AS total_collected
                    FROM payments
                    WHERE paid_on BETWEEN %s AND %s
                    """,
                    (start_date, end_date)
                )
                collected_row = cursor.fetchone()

                # Expenses: from expenses, filtered by spent_on
                cursor.execute(
                    """
                    SELECT
                        COALESCE(SUM(amount), 0) AS total_expenses,
                        COUNT(*) AS expense_count
                    FROM expenses
                    WHERE spent_on BETWEEN %s AND %s
                    """,
                    (start_date, end_date)
                )
                expense_row = cursor.fetchone()

        total_collected = float(collected_row["total_collected"])
        total_expenses = float(expense_row["total_expenses"])

        return {
            "start_date": start_date,
            "end_date": end_date,
            "total_revenue": float(billed_row["total_revenue"]),
            "total_outstanding": float(billed_row["total_outstanding"]),
            "dropoff_count": int(billed_row["dropoff_count"]),
            "total_collected": total_collected,
            "total_expenses": total_expenses,
            "net_income": total_collected - total_expenses,
            "expense_count": int(expense_row["expense_count"]),
        }
   
    # ---------------- PAYMENTS ----------------

    def record_payment(self, invoice_number, amount,
                        method=None, paid_on=None):
        """
        Records a payment against an existing invoice.

        - invoice_number: the invoice this payment is for.
        - amount: this payment only (not the running total).
        - method: optional ("cash", "transfer", etc.).
        - paid_on: optional "YYYY-MM-DD"; defaults to today (WAT).

        Rejects overpayments — amount cannot exceed the invoice's
        current balance. Recomputes the invoice's amount_paid and
        balance from the full payments ledger after inserting, so
        the cached values on dropoff_records are always correct.

        Returns a dict with:
          success: True/False
          message: reason if success is False
          payment: the inserted payment row (if success)
          invoice: the updated invoice snapshot (if success)
          receipt_file: path to the generated payment receipt PDF
        """
        invoice = self.get_record_by_invoice(invoice_number)
        if not invoice:
            return {
                "success": False,
                "message": f"No invoice found for {invoice_number}.",
            }

        current_balance = float(invoice["balance"] or 0)
        amount = float(amount)

        if amount <= 0:
            return {
                "success": False,
                "message": "Payment amount must be greater than zero.",
            }

        if amount > current_balance:
            return {
                "success": False,
                "message": (
                    f"Payment of ₦{amount:,.0f} exceeds the outstanding "
                    f"balance of ₦{current_balance:,.0f} on invoice "
                    f"{invoice_number}."
                ),
            }

        paid_on = paid_on or today_wat_date()

        with get_connection() as connection:
            with connection.cursor() as cursor:
                # 1. Insert the payment row
                payment_receipt_number = generate_payment_receipt_number()
                cursor.execute(
                    """
                    INSERT INTO payments
                    (payment_receipt_number, invoice_number, customer_name,
                     amount, paid_on, method)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (payment_receipt_number, invoice_number,
                     invoice["customer_name"], amount, paid_on, method)
                )

                # 2. Recompute totals from the ledger
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0) AS total_paid
                    FROM payments
                    WHERE invoice_number = %s
                    """,
                    (invoice_number,)
                )
                total_paid = float(cursor.fetchone()["total_paid"])

                total_amount = float(invoice["total_amount"])
                new_balance = max(total_amount - total_paid, 0)

                if new_balance <= 0:
                    new_status = "full"
                elif total_paid > 0:
                    new_status = "partial"
                else:
                    new_status = "none"

                # 3. Update the invoice's cached values
                cursor.execute(
                    """
                    UPDATE dropoff_records
                    SET amount_paid = %s,
                        balance = %s,
                        payment_status = %s
                    WHERE invoice_number = %s
                    """,
                    (total_paid, new_balance, new_status, invoice_number)
                )

        # 4. Build the return payload from fresh state
        payment_row = {
            "payment_receipt_number": payment_receipt_number,
            "invoice_number": invoice_number,
            "customer_name": invoice["customer_name"],
            "amount": amount,
            "paid_on": paid_on,
            "method": method,
        }
        updated_invoice = self.get_record_by_invoice(invoice_number)

        # 5. Generate the payment receipt PDF (mirrors record_dropoff)
        history = self.get_payments_for_invoice(invoice_number)
        receipt_path = generate_payment_receipt(
            payment=payment_row,
            invoice=updated_invoice,
            history=history,
        )

        return {
            "success": True,
            "payment": payment_row,
            "invoice": updated_invoice,
            "receipt_file": receipt_path,
        }

    def get_payments_for_invoice(self, invoice_number):
        """Returns all payments for an invoice, oldest first.
        Used by the payment receipt and 'how much has been paid'
        queries."""
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT payment_receipt_number, invoice_number,
                           customer_name, amount, paid_on, method, created_at
                    FROM payments
                    WHERE invoice_number = %s
                    ORDER BY paid_on ASC, created_at ASC
                    """,
                    (invoice_number,)
                )
                rows = cursor.fetchall()

        results = []
        for row in rows:
            row = dict(row)
            # paid_on is a DATE column — serialize like the rest
            if isinstance(row["paid_on"], (date, datetime)):
                row["paid_on"] = row["paid_on"].isoformat()
            results.append(row)

        return results


    def record_expense(self, description, amount, spent_on=None):
        """
        Records a business expense.

        - description: what the expense was for (e.g. "detergent").
        - amount: the amount spent (must be > 0).
        - spent_on: optional "YYYY-MM-DD"; defaults to today (WAT).

        Returns a dict with:
          success: True/False
          message: reason if success is False
          expense: the inserted expense row (if success)
        """
        if not description or not description.strip():
            return {
                "success": False,
                "message": "Expense description is required.",
            }

        amount = float(amount)
        if amount <= 0:
            return {
                "success": False,
                "message": "Expense amount must be greater than zero.",
            }

        spent_on = spent_on or today_wat_date()

        with get_connection() as connection:
            with connection.cursor() as cursor:
                expense_id = generate_expense_id()
                cursor.execute(
                    """
                    INSERT INTO expenses
                    (expense_id, description, amount, spent_on)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (expense_id, description.strip(), amount, spent_on)
                )

        return {
            "success": True,
            "expense": {
                "expense_id": expense_id,
                "description": description.strip(),
                "amount": amount,
                "spent_on": spent_on,
            },
        }


    def get_expenses(self, start_date=None, end_date=None,
                       description=None):
        """
        Returns expenses, oldest first, with an optional filter on
        date range and/or description.

        - start_date, end_date: optional "YYYY-MM-DD" strings; both
          inclusive. If only one is given, the other is open-ended.
        - description: optional partial match (case-insensitive).

        Always returns a dict with:
          total: sum of matching expense amounts
          count: number of matching expenses
          expenses: list of {expense_id, description, amount, spent_on}
        """
        query = "SELECT expense_id, description, amount, spent_on FROM expenses WHERE 1=1"
        params = []

        if start_date:
            query += " AND spent_on >= %s"
            params.append(start_date)

        if end_date:
            query += " AND spent_on <= %s"
            params.append(end_date)

        if description:
            query += " AND LOWER(description) LIKE LOWER(%s)"
            params.append(f"%{description}%")

        query += " ORDER BY spent_on ASC, created_at ASC"

        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()

        results = []
        for row in rows:
            row = dict(row)
            if isinstance(row["spent_on"], (date, datetime)):
                row["spent_on"] = row["spent_on"].isoformat()
            results.append(row)

        total = sum(float(r["amount"]) for r in results)

        return {
            "total": total,
            "count": len(results),
            "expenses": results,
        }


    def get_outstanding_balances(self, customer_name=None):
        """
        Returns all customers who currently owe money (invoices with
        balance > 0), grouped by customer name, sorted by total
        outstanding descending.

        If `customer_name` is given, only matching customers are
        returned (case-insensitive, partial match).

        Always returns a dict with:
          total_outstanding: sum of all balances (0.0 if none)
          customer_count: number of distinct customers owing
          customers: list of per-customer dicts, each with:
            customer_name: str
            invoice_count: int
            outstanding: float
            invoices: list of {invoice_number, balance, dropoff_date}
        """
        query = """
            SELECT invoice_number, customer_name, balance, dropoff_date
            FROM dropoff_records
            WHERE balance > 0
        """
        params = []

        if customer_name:
            query += " AND LOWER(customer_name) LIKE LOWER(%s)"
            params.append(f"%{customer_name}%")

        query += " ORDER BY customer_name ASC, dropoff_date ASC"

        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                rows = cursor.fetchall()

        # Group by customer name
        grouped = {}
        for row in rows:
            row = dict(row)
            # serialize dropoff_date to string
            if isinstance(row["dropoff_date"], (date, datetime)):
                row["dropoff_date"] = row["dropoff_date"].isoformat()
            elif row["dropoff_date"] is None:
                row["dropoff_date"] = None

            name = row["customer_name"]
            if name not in grouped:
                grouped[name] = {
                    "customer_name": name,
                    "invoice_count": 0,
                    "outstanding": 0.0,
                    "invoices": [],
                }
            grouped[name]["invoice_count"] += 1
            grouped[name]["outstanding"] += float(row["balance"] or 0)
            grouped[name]["invoices"].append({
                "invoice_number": row["invoice_number"],
                "balance": float(row["balance"] or 0),
                "dropoff_date": row["dropoff_date"],
            })

        customers = list(grouped.values())
        # Sort customers by outstanding descending (biggest debtor first)
        customers.sort(key=lambda c: c["outstanding"], reverse=True)

        total_outstanding = sum(c["outstanding"] for c in customers)

        return {
            "total_outstanding": total_outstanding,
            "customer_count": len(customers),
            "customers": customers,
        }


    def update_dropoff_record(self, invoice_number, customer_name=None,
                                items=None, service_type=None,
                                collection_date=None):
        """
        Updates an existing drop-off record, keyed by invoice_number.
        The invoice number NEVER changes; the receipt PDF is
        regenerated with the same number.

        Editable fields:
          - customer_name   (always allowed)
          - service_type    (always allowed)
          - collection_date (always allowed)
          - items           (only if no payments recorded)

        Passing None for any field means "leave unchanged". Passing
        an empty string for collection_date clears it.

        If items is provided and the invoice has amount_paid > 0,
        the edit is REJECTED — the owner must create a new invoice
        for additional items. This protects payment history.

        Returns:
          success: True/False
          message: reason if success is False
          record: the updated invoice snapshot (if success)
          receipt_file: path to the regenerated PDF (if success)
        """
        existing = self.get_record_by_invoice(invoice_number)
        if not existing:
            return {
                "success": False,
                "message": f"No invoice found for {invoice_number}.",
            }

        # Determine which fields are being changed
        changes = {}

        if customer_name is not None:
            changes["customer_name"] = customer_name

        if service_type is not None:
            changes["service_type"] = service_type

        if collection_date is not None:
            # Empty string clears the date
            changes["collection_date"] = collection_date or None

        if items is not None:
            # Guard: cannot change items when payments exist
            if float(existing["amount_paid"] or 0) > 0:
                return {
                    "success": False,
                    "message": (
                        f"Invoice {invoice_number} has a recorded payment "
                        f"of ₦{float(existing['amount_paid']):,.0f}. "
                        f"Items and totals cannot be edited after payment. "
                        f"To add more items, create a new drop-off record."
                    ),
                }

            # Recompute totals from new items
            new_total_units = sum(int(item["qty"]) for item in items)
            new_total_amount = sum(float(item["amount"]) for item in items)
            new_amount_paid = float(existing["amount_paid"] or 0)
            new_balance = max(new_total_amount - new_amount_paid, 0)

            if new_amount_paid <= 0:
                new_status = "none"
            elif new_balance <= 0:
                new_status = "full"
            else:
                new_status = "partial"

            changes["items"] = json.dumps(items)
            changes["total_units"] = new_total_units
            changes["total_amount"] = new_total_amount
            changes["balance"] = new_balance
            changes["payment_status"] = new_status

        if not changes:
            return {
                "success": False,
                "message": "No fields to update were provided.",
            }

        # Build and run the UPDATE atomically
        set_clause = ", ".join(f"{col} = %s" for col in changes.keys())
        values = list(changes.values()) + [invoice_number]

        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"UPDATE dropoff_records SET {set_clause} "
                    f"WHERE invoice_number = %s",
                    values
                )

        # Regenerate the PDF with the same invoice number
        updated = self.get_record_by_invoice(invoice_number)
        from core.receipt import generate_receipt
        receipt_path = generate_receipt(updated)

        return {
            "success": True,
            "record": updated,
            "receipt_file": receipt_path,
        }

record_service = RecordKeeperService()
