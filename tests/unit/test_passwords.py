import pytest

from src.helpdesk.security.passwords import (
    hash_password,
    verify_password,
)


TEST_PASSWORD = "Fictional-Test-Password-2026!"


def test_password_hashing():

    result = hash_password(TEST_PASSWORD)

    assert result != TEST_PASSWORD
    assert result.startswith("$argon2id$")


def test_correct_password():

    result = hash_password(TEST_PASSWORD)

    assert verify_password(TEST_PASSWORD, result)


def test_incorrect_password():

    result = hash_password(TEST_PASSWORD)

    assert not verify_password("wrong-password", result)


def test_unique_salts():

    hash_one = hash_password(TEST_PASSWORD)
    hash_two = hash_password(TEST_PASSWORD)

    assert hash_one != hash_two

    assert verify_password(TEST_PASSWORD, hash_one)
    assert verify_password(TEST_PASSWORD, hash_two)


def test_invalid_hash():

    assert not verify_password(
        TEST_PASSWORD,
        "invalid-hash",
    )


def test_short_password():

    with pytest.raises(ValueError):

        hash_password("short")


def test_empty_password():

    result = hash_password(TEST_PASSWORD)

    assert not verify_password("", result)