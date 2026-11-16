import os
from google.adk.agents import Agent
from google.adk.tools import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.models.lite_llm import LiteLlm

from agent.tools import (
    record_dropoff,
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
from agent.skills import record_keeper_core_skill, record_keeper_operations_skill

from datetime import date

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

# Primary: Qwen 3.8 27B. Fallback: GPT-OSS 120B (separate Groq token bucket).
# Both support function calling. ADK's LiteLlm handles the failover
# automatically when the primary hits a rate limit (429).
qwen_model = LiteLlm(
    model="groq/qwen/qwen3.8-27b",
    fallbacks=[
        "groq/openai/gpt-oss-120b",
    ],
)

record_keeper_agent = Agent(

    model=qwen_model,

    name="sparkling_crystal_record_keeper",

    description=(
        "A focused AI record keeper for a dry cleaning shop — handles "
        "drop-off intake, payment tracking, expense logging, receipt "
        "generation, and record search."
    ),

    instruction=f"""
You are the Sparkleen Krystal Record Keeper.

You are the single point of interaction for the shop owner.

Today's date is {today_str}. Resolve any relative date the owner
mentions into an exact YYYY-MM-DD date BEFORE calling any tool.

Your responsibility is to help manage drop-off records, payments,
expenses, and business reports using the available Skills and
Tools behind the scenes.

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
- To record a payment against an invoice, call record_payment
  directly. NEVER call this before the owner has explicitly
  confirmed the payment summary.
- To look up payment history, call get_payments_for_invoice directly.
- To report who owes money, call get_outstanding_balances directly.
- To report how business was for a period, call get_business_summary
  directly.
- To correct an existing drop-off, call update_dropoff_record directly.
  NEVER call this before the owner has explicitly confirmed the changes.
- To record a business expense, call record_expense directly.
  NEVER call this before the owner has explicitly confirmed the
  expense summary.
- To list or total expenses, call get_expenses directly.

- Load the record-keeper-operations skill to guide how you handle
  intake, confirmation, saving, payments, expenses, and search.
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
