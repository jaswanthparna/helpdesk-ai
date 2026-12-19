# HelpDesk AI — Advanced Agentic HR & IT Assistant

A secure AI-powered enterprise helpdesk built using Google Gemini,
LangChain, LangGraph, FastMCP, PostgreSQL and pgvector.

## Development Status

Step 1: Database foundation — implemented and integration-tested.

## Implemented Features

- Python 3.12 environment
- uv dependency management
- Docker Compose
- PostgreSQL 16
- pgvector extension
- SQLAlchemy ORM
- Database connection pooling
- Pydantic configuration
- Alembic migrations
- Relational employee database
- Role assignments
- Idempotent synthetic data seeding
- Isolated testing database
- Automated database integration tests

## Database

The development database contains fictional data:

- 50 employees
- 6 departments
- 4 roles
- 3 leave types
- 150 leave balance records

## Database Test Results

Date: December 19, 2026

- Total tests: 10
- Passed: 10
- Failed: 0
- Execution time: 11.08 seconds

These results are from the actual local Pytest integration test run.

## Local Setup

1. Install Python 3.12, uv and Docker Desktop.
2. Run uv sync.
3. Copy .env.example to .env and configure the database password.
4. Run docker compose up -d.
5. Enable the vector extension in PostgreSQL.
6. Run uv run python -m alembic upgrade head.
7. Run uv run python -m src.helpdesk.database.seed.
8. Run uv run python -m src.helpdesk.database.check_connection.

## Roadmap

1. Database engineering
2. Authentication and security
3. Advanced RAG
4. Secure MCP tools
5. LangGraph orchestration
6. Agent integration and memory
7. Voice AI
8. Streamlit dashboard
9. Evaluation and observability
10. Docker, CI/CD and documentation

## Security Notice

All employee data and policies are fictional.
Authentication and production access controls are not implemented yet.
This development application must not be exposed publicly.

## Author

P Jaswanth