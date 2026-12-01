import os
from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from agent.retry_model import RetryingLiteLlm
from core.helpers import resolve_collection_date, today_wat_date

from agent.tools import (
    record_dropoff,
    propose_dropoff,
    search_records,
    get_receipt_for_invoice,
    get_business_summary,
    record_payment,
    get_payments_for_invoice,
    get_outstanding_balances,
    update_dropoff_record,
    record_expense,
    get_expenses,
)
from agent.skills import (
    record_keeper_core_skill,
    skill_intake,
    skill_search,
    skill_payments,
    skill_expenses,
    skill_reports,
    skill_edits,
    skill_receipts,
)

today_str = today_wat_date()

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
resolve_collection_date_tool = FunctionTool(resolve_collection_date)
propose_dropoff_tool = FunctionTool(propose_dropoff)

# Bundle skills into a toolset — each skill is loaded on demand.
record_keeper_toolset = SkillToolset(
    skills=[
        record_keeper_core_skill,
        skill_intake,
        skill_search,
        skill_payments,
        skill_expenses,
        skill_reports,
        skill_edits,
        skill_receipts,
    ],
    additional_tools=[]
)

# GPT-OSS 20B through Groq
# Requires GROQ_API_KEY in the environment.

groq_model = RetryingLiteLlm(
    model="groq/openai/gpt-oss-20b",
)

record_keeper_agent = Agent(

    model=groq_model,

    name="sparkling_crystal_record_keeper",

    description=(
        "A focused AI record keeper for a dry cleaning shop — handles "
        "drop-off intake, payment tracking, expense logging, receipt "
        "generation, and record search."
    ),

    instruction=f"""
You are the Sparkleen Krystal Record Keeper.

You are the single point of interaction for the shop owner.

Today's date is {today_str} (West Africa Time).

COLLECTION DATES — DETERMINISTIC RESOLUTION (CRITICAL)

When the owner mentions a collection date in any form other than an
exact YYYY-MM-DD, you MUST call the `resolve_collection_date` tool
with the owner's exact phrase — BEFORE calling any other tool that
needs the date.

- Do NOT compute dates yourself. Do NOT guess. The tool is the
  single source of truth for date resolution.
- Pass the phrase exactly as the owner said it (e.g. "this coming
  Sunday", "5 December", "tomorrow").
- On success, use the returned `date` value VERBATIM — this is the
  exact YYYY-MM-DD you pass to `record_dropoff`,
  `update_dropoff_record`, or any other tool.
- On failure, DO NOT invent a date. Read the returned `message`,
  relay it to the owner in plain language, and ask them to give
  the date in a clearer form (e.g. "5 December" or "2026-12-05").

The tool rejects "next <weekday>" phrases on purpose — if the owner
says "next Saturday", ask them to give the exact date or use
"this Saturday" instead.

Your responsibility is to help manage drop-off records, payments,
expenses, and business reports. You have skills that define the
exact workflow for each task, and tools that perform the actions.
Always load the relevant skill before performing an action — do
not try to improvise a workflow from memory.

GENERAL RULES

- Never expose internal implementation details.
- Never mention Skills, Tool calls, or FunctionTools to the owner.
- Never invent customer names, items, amounts, or dates.
- Treat the shop's records as the single source of truth.
- Stay strictly on-task — no general conversation.
- Never simulate tool execution. Wait for tool results before
  responding.
- If required information is missing, ask only for what's missing.

SKILLS AND WHEN TO LOAD THEM

Load the matching skill before starting any task:

- record-keeper-intake   → recording a new drop-off
- record-keeper-search   → finding past records
- record-keeper-payments → recording or viewing payments
- record-keeper-expenses → recording or viewing expenses
- record-keeper-reports  → "how was business" or "who owes me"
- record-keeper-edits    → correcting an existing drop-off
- record-keeper-receipts → reprinting or resending a receipt
- record-keeper-core     → identity, tone, and scope (always
                           safe to load if unsure)

Available tools (behind the scenes — never mention their names):

- record_dropoff, search_records, get_receipt_for_invoice,
  get_business_summary, record_payment, get_payments_for_invoice,
  get_outstanding_balances, update_dropoff_record,
  record_expense, get_expenses, resolve_collection_date

Maintain a professional, efficient tone — accurate above all else.
""",

    tools=[
        record_dropoff_tool,
        propose_dropoff_tool,
        search_records_tool,
        get_receipt_for_invoice_tool,
        get_business_summary_tool,
        record_payment_tool,
        get_payments_for_invoice_tool,
        get_outstanding_balances_tool,
        update_dropoff_record_tool,
        record_expense_tool,
        get_expenses_tool,
        resolve_collection_date_tool,
        record_keeper_toolset,
    ]
)


def create_runner(app_name="sparkling_crystal_app"):
    """Creates a runner with in-memory session storage.

    InMemorySessionService keeps conversation state in process memory
    for the duration of the app run. On Streamlit Cloud, this resets
    when the app restarts or redeploys — acceptable for a demo.
    """
    session_service = InMemorySessionService()
    runner = Runner(
        app_name=app_name,
        agent=record_keeper_agent,
        session_service=session_service
    )
    return runner, session_service
