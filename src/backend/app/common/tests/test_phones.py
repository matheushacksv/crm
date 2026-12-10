import pytest

from app.common.phones import normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("+1 (415) 555-0100", "+1 (415) 555-0100"),
        ("(11) 9999-8888", "+5511999998888"),
        ("11 3333-4444", "+551133334444"),
        ("+55 11 99999-8888", "+5511999998888"),
        ("5511999998888", "+5511999998888"),
        ("551133334444", "+551133334444"),
        ("011 99999 8888", "+5511999998888"),
        ("  (21) 98888-7777 ", "+5521988887777"),
        ("1234567", "1234567"),
    ],
)
def test_valid(raw, expected):
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "abc",
        "12345",
        "+1 abc 555",
        "+55 11 1234",
        "(11) 1999-8888",
        "(10) 99999-8888",
        "+55 11 11111-1111",
    ],
)
def test_invalid(raw):
    with pytest.raises(ValueError, match="Invalid phone"):
        normalize_phone(raw)
