# HelpDesk AI

An HR and IT helpdesk agent you can type or talk to. It answers policy
questions with sources, looks up employee records through MCP, and prepares
support tickets that are only created after the employee approves them.

Built with LangGraph, Google Gemini, FastMCP, PostgreSQL with pgvector,
Faster Whisper, Piper and Streamlit. All people and policies are fictional.

| Assignment requirement | How it works here |
|---|---|
| RAG with sources | Six policy documents in pgvector, vector and keyword search, checked citations |
| MCP to Postgres | FastMCP servers tied to the signed-in employee |
| Guardrails | Injection filter, PII redaction, HR/IT scope check, database permissions |
| Testing | [10 live questions](#test-questions-and-real-answers), plus unit and integration tests |
| Voice | Local speech-to-text and text-to-speech, with the same guardrails as text |
| Bonus: ticket | Mock `create_ticket_draft` and `confirm_ticket` tools with human approval |

## Run it

You need Docker and a [Gemini API key](https://aistudio.google.com/apikey).

1. Copy the example settings, then replace the four marked values in `.env`:

   ```bash
   cp .env.example .env
   ```

2. Start everything. The first build downloads the speech models, so it takes
   several minutes:

   ```bash
   docker compose up --build
   ```

3. Open <http://localhost:8501> and sign in as `E102` with your `DEMO_PASSWORD`.

The database, demo data and policies are set up automatically.

| Demo account | Role | Can see |
|---|---|---|
| E101 | HR admin | Every employee's leave |
| E102 | Employee | Own records only |
| E103 | IT support | Own records only |
| E104 | Developer | Own records only |

To ask by voice, press the microphone in the message box, speak, and send. The
transcript appears in the chat and the answer is read aloud.

## How it works

```mermaid
flowchart LR
    U[Typed question] --> A
    M[Microphone] --> W[Faster Whisper<br/>local] --> A
    A[Check session] --> G[Input guardrails<br/>block injection, redact PII]
    G --> R{Router}
    R -->|policy| P[RAG]
    R -->|employee| E[MCP: employee records]
    R -->|mixed| X[Records and policy]
    R -->|ticket| T[MCP: ticket draft]
    R -->|other| N[Refuse or ask for detail]
    P & E & X & T & N --> O[Recheck session,<br/>redact PII in output]
    O --> S[Answer with sources]
    S --> V[Piper speech<br/>local]
    T -.->|employee presses Create ticket| C[MCP: confirm ticket]
```

**Policy answers.** Vector and full-text results are merged with Reciprocal
Rank Fusion. Gemini then picks the evidence and must quote it exactly, a second
call writes claims with citation IDs, and a third checks each claim against its
evidence. If the evidence is missing, the agent says so.

**Employee data.** The model never chooses whose data to read. Each MCP server
is started with the signed-in employee's session, and the SQL query checks the
session and permission again. Getting past the text filter is therefore not
enough to read someone else's record; question 7 below tests this.

**Tickets.** The agent can only reach the MCP tools that draft and list
tickets. The confirm tool is on a separate server that only the button in the
app calls. Confirming twice does not create a second ticket.

**Voice.** Audio is not saved, and speech is processed on your own machine.
The transcript follows exactly the same path as typed text.

**What reaches Gemini.** Redacted questions and policy text. Leave balances and
profiles do not.

## Test questions and real answers

The answers below were recorded from the live agent by
[`evaluation/run_questions.py`](evaluation/run_questions.py), which also fills
in this table. The expected results are in
[`evaluation/questions.json`](evaluation/questions.json).

<!-- test-results:start -->
<!-- test-results:end -->

## Develop and test

Install Python 3.12 and [uv](https://docs.astral.sh/uv/), fill in `.env`, then:

```bash
uv sync
docker compose up -d db
uv run python -m src.helpdesk.bootstrap
uv run streamlit run app.py
```

| Check | Command | Needs |
|---|---|---|
| Unit tests | `uv run pytest tests/unit` | Nothing |
| Integration tests | See below | Database |
| The 10 questions | `uv run python -m evaluation.run_questions` | Database, Gemini |
| Whole voice path | `uv run python -m evaluation.voice_check` | Database, Gemini settings |

Integration tests refuse to run on anything except a database named
`helpdesk_test`. Create it once, then run the tests with `POSTGRES_DB` set:

```bash
docker compose exec db sh -c 'createdb -U "$POSTGRES_USER" helpdesk_test'
export POSTGRES_DB=helpdesk_test   # PowerShell: $env:POSTGRES_DB="helpdesk_test"
uv run python -m src.helpdesk.bootstrap
uv run pytest tests/integration
```

## Project layout

| Path | Contents |
|---|---|
| `app.py` | Streamlit chat, voice and ticket approval |
| `src/helpdesk/agent` | LangGraph workflow, router and handlers |
| `src/helpdesk/rag` | Ingestion, search, reranking and checked answers |
| `src/helpdesk/mcp` | MCP servers and clients |
| `src/helpdesk/security` | Guardrails, sign-in, permissions and audit log |
| `src/helpdesk/voice` | Speech-to-text and text-to-speech |
| `policies` | The HR and IT policy documents |
| `evaluation` | Test questions, runner and recorded results |

## Known limits

- The injection filter is pattern based, so it will miss some attacks. The
  permission checks behind it are what protect the data.
- PII redaction covers email addresses, Indian phone numbers, Aadhaar, PAN,
  tokens and passwords. It does not detect names or addresses.
- A policy answer makes several Gemini calls, so it takes noticeably longer than
  an employee lookup.
- There is no limit on failed sign-in attempts. Do not expose this demo publicly.
- Voice input is English only.

## What I would improve next

- A larger question set with Recall@k and MRR, to measure whether the reranker
  is worth its extra call.
- A view for IT support to assign and close tickets, and a monday.com connection.
- One long-lived MCP connection per session instead of a new process per call.
- A sign-in attempt limit and automated tests on every push.

## Author

P Jaswanth. Licensed under [Apache 2.0](LICENSE).
