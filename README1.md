# 🧺 Sparkleen Krystal Record Keeper

An AI-powered record keeper built for **Sparkleen Krystal Dry Cleaning Shop** (Warri, Delta State, Nigeria). It replaces manual notebook record-keeping with a focused AI agent that captures customer drop-offs through natural conversation, tracks payments, calculates late fees, and generates professional PDF receipts — all backed by a persistent, searchable, exportable cloud database.

Built with **Google ADK** and **Gemini 3.5 Flash**.

---

## Why This Exists

Dry cleaning shops typically track drop-offs on paper or in ad-hoc notebooks — error-prone, hard to search, and offering customers no proof of what they dropped off. This system solves that with:

- Natural-language intake ("Mrs. Chioma brought 2 shirts for ₦1,000...") instead of manual form-filling
- A mandatory confirm-before-save step, so the AI never records something it misheard
- Instant, professional PDF receipts
- Automatic 15% late fee calculation on overdue balances
- A searchable record of every drop-off, by customer, invoice number, date, or payment status
- A **payments ledger** that tracks every payment event — at drop-off or later — independently of the invoice, so "how much cash came in this week" is always accurate
- **Payment receipts** for follow-up payments, each with a unique `PAY-YYYYMMDD-NNN` number and full payment history
- **"Who owes me"** queries — per-customer outstanding balances and grand totals
- **"How was business"** reports — billed, collected, and outstanding for any period
- **Edit an existing drop-off** without changing its invoice number (name, service type, collection date, and items — with a guard against editing items once a payment is recorded)
- One-click CSV export of the full record history
- Cloud persistence — records and agent memory survive restarts, redeploys, and platform spin-downs

---

## How It Works

1. **Describe a drop-off** — via the chat interface or Telegram: items, quantities, prices, payment made, and collection date.
2. **Review the summary** — the AI echoes back exactly what it understood: items, totals, amount paid, balance due, collection date.
3. **Confirm** — only after explicit confirmation does it save the record and generate the receipt. It never saves on the first message.
4. **Get the receipt** — a professional ¼-A4 PDF receipt, ready to print or send.
5. **Record later payments** — "Chioma paid ₦2,000 for SC-..." — the bot confirms, logs the payment to the ledger, updates the invoice's balance, and generates a **payment receipt** with the full payment history on that invoice.
6. **Ask "Who owes me?"** — the bot lists every customer with an open balance, sorted highest-first, with a grand total.
7. **Ask "How was business this week?"** — the bot reports billed, collected, and outstanding for the period — three different numbers, each answering a different question.
8. **Correct a mistake** — "Change Uyoyo's name on SC-..." — the bot confirms the change and regenerates the receipt with the **same invoice number**.

The AI is intentionally narrow in scope — it does not hold general conversation. It exists to do one job well: keep accurate shop records.

---

## Architecture

```
sparkleen-krystal-record-keeper/
├── app.py                   # Streamlit app — chat interface, records dashboard, CSV export
├── telegram_bot.py          # Telegram bot (Flask health server + polling, runs on Render)
├── core/                    # Framework-agnostic business logic
│   ├── database.py          # Supabase Postgres connection + schema (psycopg)
│   ├── helpers.py           # WAT timestamps, invoice & payment-receipt number generation, type coercion
│   ├── service.py           # RecordKeeperService — all DB read/write logic
│   ├── receipt.py           # Drop-off receipt PDF (fpdf2)
│   ├── payment_receipt.py   # Payment receipt PDF (fpdf2, full payment history)
│   └── key_rotation.py      # Automatic Google API key failover on daily quota
├── agent/                   # Google ADK agent layer
│   ├── tools.py             # FunctionTools exposed to the agent
│   ├── skills.py            # Identity/tone skill + operations logic skill
│   └── agent_setup.py       # Agent, tool, and runner assembly (Postgres-backed sessions)
├── data/                    # Local scratch dir (receipt PDFs land here; gitignored)
└── receipts/                # Generated PDF receipts (gitignored)
```

**Design principle:** `core/` contains zero AI-specific code — it's plain Python business logic that could be reused with any framework. `agent/` is where Google ADK, the LLM, and tool-calling live. This separation keeps the record-keeping logic testable and independent of the AI layer.

### Data Flow

```
User (chat/Telegram) → Agent parses intent → Structured summary shown
    → User confirms → tool called (record_dropoff / record_payment /
    update_dropoff_record) → RecordKeeperService writes to Supabase
    Postgres → receipt PDF generated → Response + receipt returned
```

Agent conversation state (session memory) is persisted per-turn in Supabase via ADK's `DatabaseSessionService`, so an in-progress intake survives container restarts — the bot can be redeployed mid-conversation and still remember the pending summary.

### Database Schema

Two main tables, both created automatically on first run:

**`dropoff_records`** — one row per job (the invoice):

| Field | Type | Notes |
|---|---|---|
| `invoice_number` | TEXT | Format: `SC-YYYYMMDD-NNN`, sequential per day, **never changes** |
| `customer_name` | TEXT | |
| `items` | TEXT (JSON) | Array of `{name, qty, amount}` |
| `total_units`, `total_amount` | INTEGER, DOUBLE PRECISION | Computed from items |
| `payment_status` | TEXT | `full` / `partial` / `none` |
| `amount_paid`, `balance` | DOUBLE PRECISION | Derived from the payments ledger |
| `service_type` | TEXT | Wash & Iron / Wash Only / Iron Only |
| `dropoff_date`, `collection_date` | DATE | `dropoff_date` is **frozen** — not editable via the bot |
| `late_fee_applied` | BOOLEAN | Default FALSE |
| `created_at` | TIMESTAMP | WAT (UTC+1) |

**`payments`** — one row per payment event (the ledger):

| Field | Type | Notes |
|---|---|---|
| `payment_receipt_number` | TEXT | Format: `PAY-YYYYMMDD-NNN`, UNIQUE |
| `invoice_number` | TEXT | Foreign key → `dropoff_records.invoice_number` |
| `customer_name` | TEXT | Copied at payment time (self-contained) |
| `amount` | DOUBLE PRECISION | This payment only, not the running total |
| `paid_on` | DATE | The date money was received — used for "collected" reports |
| `method` | TEXT | Optional: `cash`, `transfer`, `at drop-off` |
| `created_at` | TIMESTAMP | |

ADK additionally manages its own `sessions` / `events` tables in the same database for agent memory.

### Payment Model

A payment made **at drop-off time** is logged to the `payments` ledger automatically, in the same transaction as the drop-off — but no separate payment receipt is generated. The drop-off receipt already shows what was paid and the balance. This keeps every at-drop-off payment in the ledger (so "collected this week" is accurate) while avoiding duplicate PDFs for the same transaction.

A payment made **later** against an existing invoice generates a **payment receipt** showing the full payment history on that invoice, with the current payment highlighted.

### Editing Rules

- **Always editable:** customer name, service type, collection date
- **Editable only if no payment exists:** items (and the totals/balance derived from them)
- **Never editable via the bot:** invoice number, drop-off date, amount paid
- **Guarantee:** the invoice number never changes. Updating a record regenerates the receipt with the **same** number — it does not create a new one.

### Late Fee Logic

Applied only at drop-off receipt generation time, only shown as a final figure (never the breakdown):

```
late_fee = balance × 15%
total_due = balance + late_fee
displayed_amount = round(total_due to nearest ₦100)
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| AI Framework | Google Agent Development Kit (ADK) |
| Language Model | Gemini 3.5 Flash |
| Database | Supabase Postgres (psycopg) |
| Agent Session Store | ADK `DatabaseSessionService` (same Supabase Postgres) |
| PDF Generation | fpdf2 |
| Web Interface | Streamlit |
| Chat Interface | Telegram Bot (python-telegram-bot) |
| Bot Web Server | Flask (health endpoints) |
| API Key Rotation | Custom `core/key_rotation.py` (two keys, daily quota failover) |
| Keep-alive | UptimeRobot pinging `/ping` |
| Deployment | Streamlit Community Cloud (dashboard) + Render (bot) |

**Why Supabase:** Render containers are ephemeral — anything stored in process memory or local disk vanishes on restart. All durable state (records, payments, agent sessions) lives in Supabase Postgres instead, so the compute layer is fully replaceable: the same repo can be redeployed anywhere with zero data loss.

---

## Configuration

The app reads these environment variables:

| Variable | Where | Purpose |
|---|---|---|
| `GOOGLE_API_KEY_1` | Render env, Streamlit secrets, local `.env` | Primary Gemini API key |
| `GOOGLE_API_KEY_2` | Render env, Streamlit secrets, local `.env` | Secondary Gemini API key (used when the first hits its daily quota) |
| `TELEGRAM_TOKEN` | Render env only | Telegram Bot API token |
| `SUPABASE_DB_URL` | Render env, Streamlit secrets | Postgres connection string (enables records, payments, and session memory) |

**API key rotation:** the bot reads two Google API keys and automatically fails over from the first to the second if the first hits its daily quota (429 / `RESOURCE_EXHAUSTED`). The active key resets to key 1 at midnight Pacific Time. This is a solo-testing convenience to stretch free-tier limits — for a paid deployment, a single paid key is simpler and recommended.

**Supabase connection string:** Project Settings → Database → Connection String → use the **transaction pooler** URI (port `6543`) on hosts without IPv6 (e.g., Render). `agent_setup.py` automatically adapts this URL for ADK's session service (`postgresql+psycopg://` prefix).

**Streamlit secrets** (`.streamlit/secrets.toml` locally, or the app's Secrets settings on Streamlit Cloud):

```toml
GOOGLE_API_KEY_1 = "your-primary-gemini-api-key"
GOOGLE_API_KEY_2 = "your-secondary-gemini-api-key"
SUPABASE_DB_URL = "postgresql://postgres.[ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres"
```

**Render environment:** set `TELEGRAM_TOKEN`, `GOOGLE_API_KEY_1`, `GOOGLE_API_KEY_2`, and `SUPABASE_DB_URL` in the service's Environment settings, then redeploy. Add a free [UptimeRobot](https://uptimerobot.com) monitor on `https://<your-app>.onrender.com/ping` (every 10 min) to prevent the free tier from spinning down.

---

## Running Locally

**1. Clone and install dependencies**

```bash
git clone <repo-url>
cd sparkleen-krystal-record-keeper
pip install -r requirements.txt
```

**2. Add your secrets**

Create `.streamlit/secrets.toml`:

```toml
GOOGLE_API_KEY_1 = "your-primary-gemini-api-key"
GOOGLE_API_KEY_2 = "your-secondary-gemini-api-key"
SUPABASE_DB_URL = "postgresql://..."
```

For the Telegram bot locally, also export the token:

```bash
export TELEGRAM_TOKEN="your-telegram-bot-token"
```

**3. Run the web app**

```bash
streamlit run app.py
```

**4. Run the Telegram bot**

```bash
python telegram_bot.py
```

---

## Features

- ✅ Natural-language drop-off intake with mandatory confirmation before saving
- ✅ Automatic invoice numbering (`SC-YYYYMMDD-NNN`)
- ✅ Payment tracking — full, partial, or no payment, with live balance calculation
- ✅ **Payments ledger** — every payment event logged independently of the invoice
- ✅ **Payment receipts** (`PAY-YYYYMMDD-NNN`) with full payment history per invoice
- ✅ **"Who owes me"** — per-customer outstanding balances, sorted highest-first, with grand total
- ✅ **"How was business"** — billed / collected / outstanding for any period (week, month, custom range)
- ✅ **Edit existing records** — name, service, collection date, items (with a payment guard) — same invoice number, receipt regenerated
- ✅ Automatic 15% late fee calculation, rounded to the nearest ₦100
- ✅ Professional ¼-A4 PDF receipts, generated instantly
- ✅ Search by customer name, invoice number, date, or payment status
- ✅ Full record history exportable to CSV
- ✅ Strict on-task scope — the AI does not engage in general conversation
- ✅ Telegram bot for on-the-go record keeping
- ✅ Persistent cloud database — records survive restarts, redeploys, and free-tier spin-downs
- ✅ Persistent agent memory — in-progress drop-off intake survives bot restarts
- ✅ Automatic Google API key rotation on daily quota exhaustion
- ✅ One database shared by both surfaces — records entered on Telegram appear in the web app instantly

---

## About This Project

Sparkleen Krystal Record Keeper is a personal project built to run my own dry cleaning business, Sparkleen Krystal, in Warri, Nigeria — and to demonstrate practical, production-oriented AI agent design: structured tool use, confirm-before-write safety patterns, persistent session state, multi-surface deployment (web dashboard + chat bot) sharing a single cloud source of truth, and a payments ledger that keeps "billed" and "collected" honestly distinct.

Built by **Ayoola Mujib Ayodele** — AI developer, educator, and consultant.
```
