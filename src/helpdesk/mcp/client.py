import os
import sys

from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import (
    StdioTransport,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

def create_mcp_client(
    access_token: str,
) -> Client:
    """
    Launch a local MCP server for a single
    authenticated employee session.
    """

    configuration_names = (
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "POSTGRES_DB",
        "DATABASE_URL",
        "JWT_SECRET",
        "JWT_ACCESS_TOKEN_MINUTES",
        "EMBEDDING_DIMENSION",
        "DEMO_MODE",
    )

    child_env = {
        name: os.environ[name]
        for name in configuration_names
        if name in os.environ
    }

    child_env["HELPDESK_ACCESS_TOKEN"] = access_token

    child_env[
        "FASTMCP_ENABLE_RICH_TRACEBACKS"
    ] = "false"

    transport = StdioTransport(
        command=sys.executable,
        args=[
            "-m",
            "src.helpdesk.mcp.server",
        ],
        cwd=str(PROJECT_ROOT),
        env=child_env,
        keep_alive=False,
    )

    return Client(transport)