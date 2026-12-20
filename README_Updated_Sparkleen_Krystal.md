# Sparkleen Krystal Record Keeper

An AI-powered bookkeeping and recordkeeping assistant developed for a
dry-cleaning business in Warri, Delta State, Nigeria.

The project demonstrates how a conversational AI agent can support
practical business operations: capturing customer drop-offs, tracking
payments, calculating outstanding balances, generating receipts, and
retrieving business records through natural-language requests.

This public repository is a **demonstration version** of a larger system
used in a live business. It is based on the production project's design,
but has a deliberately reduced deployment scope:

-   **Interface:** Streamlit web application only.
-   **Database:** Local SQLite database.
-   **No Telegram integration:** The Telegram interface belongs to the
    private production implementation.
-   **No Supabase connection:** The production implementation uses a
    cloud database; this demo uses SQLite.

The production repository remains private because it supports ongoing
business operations and contains implementation details that are not
part of this public demonstration.

## What the project demonstrates

The application is designed around the recordkeeping workflow of a
dry-cleaning shop. Instead of requiring the owner to navigate multiple
forms, the user can describe a transaction conversationally and have the
agent help process it.

Key capabilities demonstrated by the project include:

-   Natural-language customer drop-off intake.
-   A review-and-confirm step before a new record is saved.
-   Invoice numbering and transaction records.
-   Full, partial, and unpaid drop-off tracking.
-   Payment recording against existing invoices.
-   Outstanding-balance tracking and customer debt queries.
-   Business summaries that distinguish amounts billed, collected, and
    outstanding.
-   Search across customer and transaction records.
-   Editing supported fields in existing records, subject to the
    application's record-integrity rules.
-   PDF receipt generation.
-   Export of records to CSV.

The precise behaviour available in this demo is determined by the code
in this repository. Production-only integrations and deployment features
should not be assumed to be present here.

## How it works

At a high level, the application follows this flow:

1.  **The user describes a business operation.** For example, the user
    can describe a customer's laundry drop-off or ask about an existing
    record.
2.  **The AI agent interprets the request.** It identifies the intended
    operation and gathers the relevant information.
3.  **The user reviews important transaction details.** For new
    drop-offs, the agent presents a structured summary for confirmation
    before saving.
4.  **The application executes the relevant operation.** The agent uses
    application tools and business logic to create, retrieve, or update
    records.
5.  **The application returns the result.** Depending on the operation,
    this may include a confirmation, a business summary, or a generated
    receipt.

The agent is intended to support a focused business workflow rather than
act as a general-purpose conversational assistant.

## Architecture and design

The project combines an AI agent with application logic and structured
business records.

-   **AI agent:** Interprets natural-language requests and selects the
    relevant application operation.
-   **Tools and business logic:** Handle recordkeeping operations such
    as drop-offs, payments, searches, summaries, and receipt generation.
-   **SQLite:** Stores the demonstration application's business records
    locally.
-   **Streamlit:** Provides the web-based chat and application
    interface.
-   **PDF and CSV outputs:** Provide printable transaction receipts and
    exportable records.

A central design principle is to keep business operations grounded in
structured records. The language model helps interpret requests and
communicate results; it should not be treated as the authoritative
source of transaction history. When answering questions about recorded
business activity, the application should retrieve the relevant
information from the database.

## Important engineering decisions

### Confirm before saving

A natural-language model can misunderstand names, quantities, dates, or
amounts. For that reason, the drop-off workflow includes a review step:
the agent presents the interpreted transaction details and waits for the
user's confirmation before saving.

This places an explicit human check between language interpretation and
a consequential database write.

### Model payments as business events

A customer may pay the full amount at drop-off, make a partial payment,
or pay an outstanding balance later. The recordkeeping design therefore
needs to distinguish an invoice from the payment activity associated
with it.

This makes it possible to track what was billed, what has actually been
collected, and what remains outstanding.

### Keep business data separate from conversational recollection

During development and real-world use, accumulated agent conversation
history created unnecessary context overhead and made it important to
distinguish remembered conversation from authoritative business records.

The design was adjusted so that operational questions are answered by
retrieving the relevant records from the database, rather than relying
on the language model's conversational recollection. This supports more
grounded answers and avoids repeatedly carrying old business
conversations into unrelated requests.

## Demonstration scope versus production system

This repository is a public demonstration, not a copy of the complete
production deployment.

  -----------------------------------------------------------------------
  Area                    Public demonstration    Private production
                                                  system
  ----------------------- ----------------------- -----------------------
  User interface          Streamlit web           Streamlit and Telegram
                          application             

  Database                SQLite                  Supabase PostgreSQL

  Business workflow       Demonstrates core       Used in the live
                          recordkeeping           business workflow
                          operations              

  Deployment integrations Demo configuration      Production deployment
                                                  and integrations
  -----------------------------------------------------------------------

The production implementation evolved from the same business need and
design direction. It includes integrations and operational components
that are intentionally not exposed in this repository.

The public demo should therefore be understood as an illustration of the
approach and capabilities, not as a claim that every production
integration is included.

## Technology

The demonstration project uses the technologies and dependencies
declared in this repository, including:

-   Python
-   Google Agent Development Kit (ADK)
-   Groq-hosted language model
-   Streamlit
-   SQLite
-   `fpdf2` for PDF receipt generation

See `requirements.txt` and the application configuration for the exact
dependency versions and runtime settings. The production implementation
has a different database and interface configuration.

## Running the demonstration

1.  Clone this repository.
2.  Install the dependencies listed in `requirements.txt`.
3.  Configure the required model API credentials using the method
    expected by the application.
4.  Start the Streamlit application using the repository's entry point.

Do not commit API keys, passwords, database files containing real
customer information, or other secrets to the repository. Use
environment variables or Streamlit secrets for credentials.

## About the project

Sparkleen Krystal Record Keeper began as a practical effort to improve
recordkeeping in a real dry-cleaning business. Its design was shaped by
the shop's existing paper-based workflow and the need to handle real
operational cases, including unpaid drop-offs, partial payments,
outstanding balances, and transaction corrections.

The project explores a practical application of AI agents: using
natural-language interaction to make structured business operations
easier while keeping important records in a database.

**Built by Ayoola Mujib Ayodele**\
AI developer and educator

------------------------------------------------------------------------

*Note for maintainers: Keep this README aligned with the code in this
public demo. If a feature or integration exists only in the private
production system, describe it as production-only rather than implying
it is available in this repository.*
