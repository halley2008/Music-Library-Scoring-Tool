import pytest

from app.services.auth import validate_password_policy


def test_password_requires_eight_characters():
    with pytest.raises(ValueError, match="至少 8 位"):
        validate_password_policy("1234567")


def test_password_rejects_more_than_72_utf8_bytes():
    with pytest.raises(ValueError, match="72 字节"):
        validate_password_policy("a" * 73)


def test_password_accepts_valid_value():
    validate_password_policy("12345678")
