"""One spelling per category.

The Category column took whatever was typed, so one answer was stored as
"Non IT to IT", "Non IT - IT", "Non IT-IT" and "Non IT toIT", and Statistics
counted four categories. A typed value now becomes the option it means.
"""
import re

# Typed in ways that squashing the punctuation alone doesn't bring together.
_ALIASES = {
    "nonitit": "Non IT to IT",
    "nonittoit": "Non IT to IT",
    "experiencedihr": "Experienced in HR",
    "experiencedinhr": "Experienced in HR",
    "experiencedihrcareergap": "Experienced in HR + Career Gap",
    "experiencedinhrcareergap": "Experienced in HR + Career Gap",
}


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.lower())


def corrected(value: str) -> str:
    """The value with a known misspelling put right; any other as it is."""
    return _ALIASES.get(_key(value), " ".join(value.split()))


def match_category(value: str | None, options: list[str]) -> str | None:
    """The option this value means, or None if it is none of them."""
    if value is None or not value.strip():
        return None
    key = _key(corrected(value))
    return next((option for option in options if _key(option) == key), None)


def tidy_options(options: list[str], used: list[str]) -> list[str]:
    """The list with its own misspellings corrected and doubles dropped, and
    the corrected categories entries already use added at the end."""
    tidy: dict[str, str] = {}
    for option in options:
        tidy.setdefault(_key(corrected(option)), corrected(option))
    for value in used:
        if _key(value) in _ALIASES:
            tidy.setdefault(_key(corrected(value)), corrected(value))
    return list(tidy.values())
