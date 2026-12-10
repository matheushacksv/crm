"""CNPJ validation: numeric and the alphanumeric format (Receita Federal, 2026)."""

import re

_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_W2 = (6, *_W1)


def clean_cnpj(raw: str) -> str:
    return re.sub(r"[./\-\s]", "", raw).upper()


def _check_digit(chars: str, weights: tuple[int, ...]) -> int:
    total = sum((ord(c) - 48) * w for c, w in zip(chars, weights, strict=True))
    r = total % 11
    return 0 if r < 2 else 11 - r


def is_valid_cnpj(cnpj: str) -> bool:
    """`cnpj` must already be cleaned (see `clean_cnpj`)."""
    if not re.fullmatch(r"[A-Z0-9]{12}[0-9]{2}", cnpj) or len(set(cnpj)) == 1:
        return False
    return cnpj[12:] == f"{_check_digit(cnpj[:12], _W1)}{_check_digit(cnpj[:13], _W2)}"
