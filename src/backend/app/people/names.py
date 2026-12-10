import re

_PARTICLES = frozenset({"da", "de", "do", "das", "dos", "e", "di", "du", "del", "la"})
_PHONE_LIKE = re.compile(r"[\d\s()+\-.]+")


def split_name(name: str) -> tuple[str, str, str]:
    """Return (formatted_name, first_name, last_name). Phone-like names are kept as is."""
    name = " ".join(name.split())
    if _PHONE_LIKE.fullmatch(name) and any(c.isdigit() for c in name):
        return name, name, ""
    words = [
        w.lower()
        if i and w.lower() in _PARTICLES
        else "-".join(p.capitalize() for p in w.split("-"))
        for i, w in enumerate(name.split())
    ]
    if not words:
        return "", "", ""
    return " ".join(words), words[0], " ".join(words[1:])
