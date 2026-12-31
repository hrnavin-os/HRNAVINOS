"""What a name, a mobile number, an email and a date have to look like before
a form is accepted. The browser checks the same things first
(frontend/src/utils/contactRules.js); these are for whoever goes round it.

Each returns the value to store, or raises ValueError with a sentence for the
person who typed it.
"""
import re
from datetime import date, datetime, timedelta, timezone

from email_validator import EmailNotValidError, validate_email

from app.config.settings import settings

_INDIAN_MOBILE = re.compile(r"[6-9]\d{9}")


def check_name(value: str) -> str:
    name = " ".join(value.split())
    if any(char.isdigit() for char in name):
        raise ValueError("Enter a name, without numbers in it.")
    if sum(char.isalpha() for char in name) < 2:
        raise ValueError("Enter the full name.")
    return name


def check_mobile(value: str) -> str:
    """A 10-digit Indian mobile, with or without +91 or a 0 in front, or an
    overseas number written with its + country code."""
    typed = value.strip()
    message = "Enter a valid 10-digit mobile number."
    if re.search(r"[^\d\s()+\-.]", typed):
        raise ValueError(message)
    digits = re.sub(r"\D", "", typed)
    if typed.startswith("+") and not digits.startswith("91"):
        if not 8 <= len(digits) <= 15:
            raise ValueError("Enter a valid mobile number with its country code.")
        return typed
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _INDIAN_MOBILE.fullmatch(digits) or len(set(digits)) == 1:
        raise ValueError(message)
    return typed


def check_email(value: str) -> str:
    try:
        # No lookup of the domain: a slow DNS server mustn't hold up a form.
        return validate_email(value.strip(), check_deliverability=False).normalized
    except EmailNotValidError as exc:
        raise ValueError("Enter a valid email address, like name@gmail.com.") from exc


def institute_today() -> date:
    return (datetime.now(timezone.utc) + timedelta(minutes=settings.MEET_UTC_OFFSET_MINUTES)).date()


def check_past_date(value: date) -> date:
    """A day something already happened on: today or before, and not a slip of
    the year such as 2003 for 2023."""
    if value > institute_today():
        raise ValueError("The date can't be in the future.")
    if value.year < 2015:
        raise ValueError("Check the year of the date.")
    return value
