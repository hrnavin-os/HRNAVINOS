"""What makes a password too easy to guess, and random temporary ones.

A capital letter and a digit alone let through the institute's own patterns:
a name with "@123" after it, the brand with a year, a mobile number.
"""
import re
import secrets

from app.models.user import User

# Words the institute's shared passwords were built from, and the usual ones.
_COMMON_WORDS = ("password", "passw0rd", "changeme", "welcome", "admin", "hrnavinos", "learner", "qwerty", "abc123")
# Runs somebody types to satisfy "must contain a digit".
_RUNS = ("12345", "54321", "00000", "11111", "98765")

# No 0/O, 1/l/I: these are read out over the phone and typed off WhatsApp.
_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWER = "abcdefghijkmnpqrstuvwxyz"
_DIGITS = "23456789"


def _letters(text: str | None) -> str:
    return re.sub(r"[^a-z]", "", (text or "").lower())


def password_problem(password: str, user: User) -> str | None:
    """Why this password is too easy to guess for this person, or None."""
    lowered = password.lower()
    if any(word in lowered for word in _COMMON_WORDS):
        return "That password is too easy to guess. Leave out common words and the institute's name."
    if any(run in password for run in _RUNS):
        return "That password is too easy to guess. Leave out number runs such as 12345."
    own = {_letters(user.first_name), _letters(user.last_name), _letters((user.email or "").split("@")[0])}
    if any(len(name) >= 4 and name in _letters(password) for name in own):
        return "That password is too easy to guess. Leave your own name and email out of it."
    mobile = re.sub(r"\D", "", user.phone or "")[-10:]
    if len(mobile) == 10 and mobile in re.sub(r"\D", "", password):
        return "That password is too easy to guess. Leave your mobile number out of it."
    return None


def temporary_password() -> str:
    """A random password for one sign-in, after which they choose their own."""
    while True:
        password = "".join(secrets.choice(_UPPER + _LOWER + _DIGITS) for _ in range(12))
        if (
            any(c in _UPPER for c in password)
            and any(c in _LOWER for c in password)
            and any(c in _DIGITS for c in password)
        ):
            return password
