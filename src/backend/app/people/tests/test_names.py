import pytest

from app.people.names import split_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "maria DA silva dos santos",
            ("Maria da Silva dos Santos", "Maria", "da Silva dos Santos"),
        ),
        ("  joao   pedro ", ("Joao Pedro", "Joao", "Pedro")),
        ("ana-maria souza", ("Ana-Maria Souza", "Ana-Maria", "Souza")),
        ("de souza", ("De Souza", "De", "Souza")),
        ("madonna", ("Madonna", "Madonna", "")),
        ("(11) 99999-8888", ("(11) 99999-8888", "(11) 99999-8888", "")),
        ("+55  11 99999", ("+55 11 99999", "+55 11 99999", "")),
        ("---", ("---", "---", "")),
        ("", ("", "", "")),
    ],
)
def test_split_name(raw, expected):
    assert split_name(raw) == expected
