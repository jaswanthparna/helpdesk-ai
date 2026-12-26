import os
import sys

from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import (
    StdioTransport,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]


def build_mcp_connection(
    access_token: str,
) -> dict:
    """
    Build shared configuration for our MCP clients.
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

    child_env[
        "FASTMCP_MASK_ERROR_DETAILS"
    ] = "true"

    child_env["FASTMCP_SHOW_SERVER_BANNER"] = "false"

    child_env["FASTMCP_LOG_LEVEL"] = "WARNING"

    return {
        "transport": "stdio",
        "command": sys.executable,
        "args": [
            "-m",
            "src.helpdesk.mcp.server",
        ],
        "cwd": str(PROJECT_ROOT),
        "env": child_env,
    }


def create_mcp_client(
    access_token: str,
) -> Client:

    connection = build_mcp_connection(
        access_token
    )

    transport = StdioTransport(
        command=connection["command"],
        args=connection["args"],
        cwd=connection["cwd"],
        env=connection["env"],
        keep_alive=False,
    )

    return Client(transport)