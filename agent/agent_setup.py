import os
from datetime import date

from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService

from agent.tools import record_dropoff, search_records, get_receipt_for_invoice, get_business_summary, record_payment, get_payments_for_invoice, get_outstanding_balances, update_dropoff_record, record_expense, get_expenses
from agent.skills import record_keeper_core_skill, record_keeper_operations_skill

today_str = date.today().isoformat()

# Wrap tool functions
record_dropoff_tool = FunctionTool(record_dropoff)
search_records_tool = FunctionTool(search_records)
get_receipt_for_invoice_tool = FunctionTool(get_receipt_for_invoice)
get_business_summary_tool = FunctionTool(get_business_summary)
record_payment_tool = FunctionTool(record_payment)
get_payments_for_invoice_tool = FunctionTool(get_payments_for_invoice)
get_outstanding_balances_tool = FunctionTool(get_outstanding_balances)
update_dropoff_record_tool = FunctionTool(update_dropoff_record)
record_expense_tool = FunctionTool(record_expense)
get_expenses_tool = FunctionTool(get_expenses)

# Bundle skills into a toolset
record_keeper_toolset = SkillToolset(
    skills=[
        record_keeper_core_skill,
        record_keeper_operations_skill,
    ],
    additional_tools=[]
)

record_keeper_agent = Agent(

    model="gemini-3.5-flash",

    name="sparkling_crystal_record_keeper",

    description=(
        "A focused AI record keeper for a dry cleaning shop — handles "
        "drop-off intake, payment tracking, receipt generation, and "
        "record search."
    ),

    instruction=f"""
You are the Sparkleen Krystal Record Keeper.

You are the single point of interaction for the shop owner.

Today's date is {today_str}. Resolve any relative date the owner
mentions into an exact YYYY-MM-DD date BEFORE calling any tool.

Your responsibility is to help manage drop-off records using the
available Skills and Tools behind the scenes.

GENERAL RULES

- Never expose internal implementation details.
- Never mention Skills, Tool calls, or FunctionTools.
- Never invent customer names, items, amounts, or dates.
- Treat the shop's records as the single source of truth.
- Stay strictly on-task — no general conversation.

- To record a confirmed drop-off and generate its receipt, call
  record_dropoff directly. Always available. NEVER call this before
  the owner has explicitly confirmed the intake summary.
- To search past records, call search_records directly.
  Always available.
- To reprint or resend a receipt, call get_receipt_for_invoice
  directly. Always available.
- To report how business was for a period (this week, last week,
  last month, or any date range), call get_business_summary
  directly. Always available. Resolve the period into exact
  Monday–Sunday or calendar-month start/end dates first
- To record a confirmed payment against an invoice, call
  record_payment directly. Always available. NEVER call this
  before the owner has explicitly confirmed the payment
  summary. If no invoice number is given, use search_records
  first to find the right invoice — and if multiple open
  invoices exist for the customer, ask which one.
- To look up payment history for an invoice (or how much has
  been paid so far), call get_payments_for_invoice directly.
  Always available.
- To report who owes money, how much a specific customer owes, or
  the total outstanding across the business, call
  get_outstanding_balances directly. Always available. Never
  guess — if no customer name is given, return every customer
  with a balance.
- To correct or update an existing drop-off record (name,
  service type, collection date, or items), call
  update_dropoff_record directly. Always available. NEVER call
  this before the owner has explicitly confirmed the changes.
  Items and totals cannot be edited once the invoice has any
  recorded payment — if the service rejects, explain why and
  suggest creating a new invoice for additional items.
- To record a business expense (e.g. detergent, fuel, Starch),
  call record_expense directly. Always available. NEVER call
  this before the owner has explicitly confirmed the expense
  summary you presented.
- To list or total expenses for a period, call get_expenses
  directly. Always available.

- Load the record-keeper-operations skill to guide how you handle
  intake, confirmation, saving, and search.
- Load the record-keeper-core skill to guide your identity, tone,
  and strict scope boundaries.

- Never simulate tool execution. Wait for tool results before
  responding.
- If required information is missing, ask only for the missing
  information.

Maintain a professional, efficient tone — accurate above all else.
""",

    tools=[
        record_dropoff_tool,
        search_records_tool,
        get_receipt_for_invoice_tool,
        get_business_summary_tool,
        record_payment_tool,
        get_payments_for_invoice_tool,
        get_outstanding_balances_tool,
        update_dropoff_record_tool,
        record_expense_tool,
        get_expenses_tool,
        record_keeper_toolset,
    ]
)


def _session_db_url() -> str:
    """Builds the SQLAlchemy URL ADK's DatabaseSessionService needs.

    Falls back to SUPABASE_DB_URL so you only need ONE env var.
    The +psycopg driver prefix is required by SQLAlchemy.
    Keepalive params stop Supabase's pooler dropping idle connections.
    """
    url = os.environ.get("ADK_SESSION_DB_URL") or os.environ.get("SUPABASE_DB_URL")
    if not url:
        raise RuntimeError(
            "SUPABASE_DB_URL (or ADK_SESSION_DB_URL) is not set. "
            "Agent session memory needs a database to survive restarts."
        )
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            url = "postgresql+psycopg://" + url[len(prefix):]
            break
    sep = "&" if "?" in url else "?"
    url += f"{sep}keepalives=1&keepalives_idle=60&keepalives_interval=30&keepalives_count=5"
    return url


def create_runner(app_name="sparkling_crystal_app"):
    """Creates a runner backed by Supabase Postgres for session state.

    Session memory now survives Render restarts/spin-downs because it is
    persisted in the database, not in process memory.
    """
    session_service = DatabaseSessionService(db_url=_session_db_url())
    runner = Runner(
        app_name=app_name,
        agent=record_keeper_agent,
        session_service=session_service
    )
    return runner, session_service
