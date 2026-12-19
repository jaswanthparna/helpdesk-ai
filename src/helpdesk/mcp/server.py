import os
import logging

from collections.abc import Callable
from typing import TypeVar

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from src.helpdesk.security.authorization import (
    AuthorizationError,
)
from src.helpdesk.security.tokens import TokenError
from src.helpdesk.security.sessions import (
    validate_session,
)

from src.helpdesk.services.employee_service import (
    EmployeeProfile,
    get_my_profile as profile_service,
)

from src.helpdesk.services.leave_service import (
    LeaveBalanceResponse,
    get_leave_balances,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

def execute_securely(
    operation: Callable[[], T],
) -> T:
    """
    Return safe tool errors without exposing
    internal application details.
    """

    try:
        return operation()

    except AuthorizationError:
        raise ToolError(
            "Access denied: insufficient permission "
            "or unavailable session."
        ) from None

    except TokenError:
        raise ToolError(
            "Session invalid or expired. "
            "Please authenticate again."
        ) from None

    except ValueError:
        raise ToolError(
            "Invalid tool parameters."
        ) from None

    except Exception:
        logger.error(
            "Employee data operation failed."
        )

        raise ToolError(
            "The employee data service is unavailable."
        ) from None

def create_mcp_server(
    access_token: str,
) -> FastMCP:
    """
    Create a server bound to one authenticated session.
    """

    validate_session(access_token)

    server = FastMCP("HelpDesk AI")

    @server.tool
    def get_my_profile() -> EmployeeProfile:
        """
        Retrieve the authenticated employee's profile,
        including employee ID, name and department.
        """

        return execute_securely(
            lambda: profile_service(access_token)
        )

    @server.tool
    def get_my_leave_balance(
        year: int | None = None,
    ) -> LeaveBalanceResponse:
        """
        Retrieve annual, casual and sick leave balances
        for the authenticated employee.

        When year is omitted, use the current year.
        """

        return execute_securely(
            lambda: get_leave_balances(
                access_token=access_token,
                year=year,
            )
        )

    @server.tool
    def get_employee_leave_balance(
        employee_id: str,
        year: int | None = None,
    ) -> LeaveBalanceResponse:
        """
        Retrieve the specified employee's leave balances.

        Access to another employee's records requires
        the appropriate HR permission.
        """

        return execute_securely(
            lambda: get_leave_balances(
                access_token=access_token,
                target_employee_id=employee_id,
                year=year,
            )
        )

    return server

def main() -> None:

    access_token = os.environ.pop(
        "HELPDESK_ACCESS_TOKEN",
        None,
    )

    if not access_token:
        raise RuntimeError(
            "An authenticated MCP session is required."
        )

    server = create_mcp_server(access_token)

    server.run(transport="stdio")

if __name__ == "__main__":
    main()