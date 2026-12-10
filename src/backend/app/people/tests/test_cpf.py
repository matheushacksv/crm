import pytest

from app.people.cpf import is_valid_cpf


@pytest.mark.parametrize("cpf", ["52998224725", "12345678909"])
def test_valid(cpf):
    assert is_valid_cpf(cpf)


@pytest.mark.parametrize(
    "cpf", ["", "123", "11111111111", "52998224724", "52998224735", "5299822472a", "123456789091"]
)
def test_invalid(cpf):
    assert not is_valid_cpf(cpf)
