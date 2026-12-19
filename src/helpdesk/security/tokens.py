from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from ..core.config import settings
from .authentication import AuthenticatedEmployee


ALGORITHM = "HS256"
ISSUER = "helpdesk-ai"
AUDIENCE = "helpdesk-api"


class TokenError(Exception):
    pass


def get_signing_key() -> str:

    if settings.JWT_SECRET is None:
        raise RuntimeError("JWT secret is not configured.")

    secret = settings.JWT_SECRET.get_secret_value()

    if len(secret.encode("utf-8")) < 32:
        raise RuntimeError("JWT secret is too short.")

    return secret


def create_access_token(
    user: AuthenticatedEmployee,
) -> str:

    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.JWT_ACCESS_TOKEN_MINUTES
    )

    payload = {
        "sub": user.employee_id,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "type": "access",
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "jti": str(uuid4()),
    }

    return jwt.encode(
        payload,
        get_signing_key(),
        algorithm=ALGORITHM,
    )


def verify_access_token(token: str) -> dict:

    try:

        payload = jwt.decode(
            token,
            get_signing_key(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={
                "require": [
                    "sub",
                    "iss",
                    "aud",
                    "type",
                    "iat",
                    "nbf",
                    "exp",
                    "jti",
                ]
            },
        )

    except jwt.ExpiredSignatureError as exc:

        raise TokenError("Access token has expired.") from exc

    except jwt.InvalidTokenError as exc:

        raise TokenError("Invalid access token.") from exc

    if payload["type"] != "access":

        raise TokenError("Invalid token type.")

    if not isinstance(payload["sub"], str) or not payload["sub"]:

        raise TokenError("Invalid employee identity.")

    return payload