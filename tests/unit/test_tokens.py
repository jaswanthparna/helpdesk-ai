import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from pydantic import SecretStr

from src.helpdesk.core.config import settings

from src.helpdesk.security.authentication import (
    AuthenticatedEmployee,
)

from src.helpdesk.security.tokens import (
    create_access_token,
    verify_access_token,
    TokenError,
)


@pytest.fixture(autouse=True)
def test_secret(monkeypatch):

    monkeypatch.setattr(
        settings,
        "JWT_SECRET",
        SecretStr(secrets.token_urlsafe(48)),
    )


@pytest.fixture
def employee():

    return AuthenticatedEmployee(
        employee_id="E102",
        full_name="Demo Employee",
        department="Engineering",
        roles=("employee",),
    )


def test_token_creation(employee):

    token = create_access_token(employee)

    assert len(token.split(".")) == 3


def test_valid_token(employee):

    token = create_access_token(employee)

    claims = verify_access_token(token)

    assert claims["sub"] == "E102"
    assert claims["type"] == "access"


def test_expired_token(employee):

    token = create_access_token(employee)

    claims = verify_access_token(token)

    claims["exp"] = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    expired_token = jwt.encode(
        claims,
        settings.JWT_SECRET.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(TokenError, match="expired"):
        verify_access_token(expired_token)


def test_forged_signature(employee):

    token = create_access_token(employee)

    claims = verify_access_token(token)

    forged_token = jwt.encode(
        claims,
        secrets.token_urlsafe(48),
        algorithm="HS256",
    )

    with pytest.raises(TokenError):
        verify_access_token(forged_token)


def test_wrong_audience(employee):

    token = create_access_token(employee)

    claims = verify_access_token(token)

    claims["aud"] = "another-application"

    wrong_token = jwt.encode(
        claims,
        settings.JWT_SECRET.get_secret_value(),
        algorithm="HS256",
    )

    with pytest.raises(TokenError):
        verify_access_token(wrong_token)


def test_invalid_token():

    with pytest.raises(TokenError):
        verify_access_token("invalid-token")


def test_unique_token_ids(employee):

    first = verify_access_token(
        create_access_token(employee)
    )

    second = verify_access_token(
        create_access_token(employee)
    )

    assert first["jti"] != second["jti"]


def test_no_sensitive_claims(employee):

    claims = verify_access_token(
        create_access_token(employee)
    )

    assert "password" not in claims
    assert "password_hash" not in claims
    assert "full_name" not in claims
    assert "roles" not in claims