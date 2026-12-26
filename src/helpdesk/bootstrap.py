"""
Prepare the database for the demo.

Every step can be repeated safely, so this also runs
each time the application container starts.
"""

import os
import sys

from pathlib import Path

from alembic import command
from alembic.config import Config
from dotenv import load_dotenv
from sqlalchemy import text

from src.helpdesk.core.config import settings
from src.helpdesk.database.connection import (
    SessionLocal,
    engine,
)
from src.helpdesk.database.models import Employee
from src.helpdesk.database.seed import (
    SPECIAL_EMPLOYEES,
    seed_database,
)
from src.helpdesk.database.seed_permissions import (
    seed_permissions,
)
from src.helpdesk.rag.documents import load_policy_sources
from src.helpdesk.rag.embeddings import (
    GeminiPolicyEmbeddings,
)
from src.helpdesk.rag.ingestion import ingest_policy
from src.helpdesk.security.passwords import hash_password


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def check_configuration() -> None:

    for name in ("JWT_SECRET", "GOOGLE_API_KEY"):

        value = (os.getenv(name) or "").strip()

        if not value or value.startswith("replace_with"):

            sys.exit(f"Set {name} in .env first.")

    if (os.getenv("DEMO_PASSWORD") or "").startswith(
        "replace_with"
    ):

        sys.exit("Set DEMO_PASSWORD in .env first.")


def migrate() -> None:

    with engine.begin() as connection:

        connection.execute(
            text("CREATE EXTENSION IF NOT EXISTS vector")
        )

    config = Config(str(PROJECT_ROOT / "alembic.ini"))

    config.set_main_option(
        "script_location",
        str(PROJECT_ROOT / "migrations"),
    )

    command.upgrade(config, "head")


def set_demo_passwords(
    password: str,
) -> list[str]:
    """
    Give the named demo employees a password.

    An existing password is never changed.
    """

    if not settings.DEMO_MODE:

        raise RuntimeError(
            "Demo passwords require demo mode."
        )

    updated = []

    with SessionLocal.begin() as db:

        for number in SPECIAL_EMPLOYEES:

            employee = db.get(Employee, f"E{number}")

            if (
                employee is not None
                and not employee.password_hash
            ):

                employee.password_hash = hash_password(
                    password
                )

                updated.append(employee.employee_id)

    return updated


def ingest_policies() -> None:

    embeddings = GeminiPolicyEmbeddings()

    for source in load_policy_sources():

        result = ingest_policy(source, embeddings)

        print(
            f"{result.policy_code}: {result.status}, "
            f"{result.total_chunks} chunks"
        )


def main() -> None:

    load_dotenv()

    check_configuration()

    migrate()

    seed_database()

    seed_permissions()

    password = os.getenv("DEMO_PASSWORD")

    if password:

        updated = set_demo_passwords(password)

        print(
            "Demo passwords set for: "
            f"{', '.join(updated) or 'none, already set'}"
        )

    ingest_policies()

    print("HelpDesk AI is ready.")


if __name__ == "__main__":

    main()
