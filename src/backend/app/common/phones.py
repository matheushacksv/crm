import re

INVALID = "Invalid phone number."
_PHONE_CHARS = re.compile(r"\+?[\d\s()\-.]+")


def normalize_phone(raw: str) -> str:
    """Return E.164 for Brazilian numbers; foreign/unrecognized input is kept as typed."""
    raw = raw.strip()
    digits = re.sub(r"\D", "", raw)
    if not _PHONE_CHARS.fullmatch(raw) or len(digits) < 7:
        raise ValueError(INVALID)
    if raw.startswith("+"):
        if not digits.startswith("55"):
            return raw
        national = digits[2:]
    else:
        digits = digits.lstrip("0")
        if len(digits) in (12, 13) and digits.startswith("55"):
            national = digits[2:]
        elif len(digits) in (10, 11):
            national = digits
        else:
            return raw
    if len(national) == 10 and national[2] in "6789":  # old 8-digit mobile
        national = national[:2] + "9" + national[2:]
    mobile = len(national) == 11 and national[2] == "9"
    landline = len(national) == 10 and national[2] in "2345"
    if not (mobile or landline) or "0" in national[:2]:
        raise ValueError(INVALID)
    return "+55" + national
