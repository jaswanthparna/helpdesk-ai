from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
)


password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
)


def hash_password(password: str) -> str:

    if len(password) < 15:
        raise ValueError(
            "Password must contain at least 15 characters."
        )

    if len(password) > 128:
        raise ValueError("Password is too long.")

    return password_hasher.hash(password)


def verify_password(
    password: str,
    password_hash: str,
) -> bool:

    if not password or len(password) > 128:
        return False

    try:

        return password_hasher.verify(
            password_hash,
            password,
        )

    except (VerificationError, InvalidHashError):

        return False