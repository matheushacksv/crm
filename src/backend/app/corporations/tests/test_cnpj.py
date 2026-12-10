import pytest

from app.corporations.cnpj import clean_cnpj, is_valid_cnpj


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("12.ABC.345/01DE-35", "12ABC34501DE35"),
        (" 11.222.333/0001-81 ", "11222333000181"),
        ("12.abc.345/01de-35", "12ABC34501DE35"),
    ],
)
def test_clean(raw, clean):
    assert clean_cnpj(raw) == clean


@pytest.mark.parametrize("raw", ["12.ABC.345/01DE-35", "11.222.333/0001-81", "12.abc.345/01de-35"])
def test_valid(raw):
    assert is_valid_cnpj(clean_cnpj(raw))


@pytest.mark.parametrize(
    "cnpj",
    [
        "",
        "11222333000182",  # wrong DV2
        "11222333000191",  # wrong DV1
        "12ABC34501DE36",
        "1122233300018",  # too short
        "112223330001810",  # too long
        "11111111111111",  # all equal
        "12ABC34501DEAB",  # letters in the check digits
        "12ABC34501D-35",  # punctuation left in
    ],
)
def test_invalid(cnpj):
    assert not is_valid_cnpj(cnpj)
