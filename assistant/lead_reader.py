"""The reader for the Contact-sales form.

Everything in the form was written by a stranger. This reader has no tools:
it cannot send an email, give a discount or book a meeting, and it never talks
to the model. It looks at one Lead and hands back only what it has checked:

  company  the company name, only if it looks like a plain company name
  email    the email address, only if it looks like a plain email address
  product  which product the lead asked about, taken from the fixed list in crm.PRODUCTS

Anything that fails a check is left out (None). The note is never passed on:
the only thing that comes out of it is a product name from the catalogue.
"""

# Lets this file run on Python 3.9 too, like agent.py.
from __future__ import annotations

import re
from dataclasses import dataclass

from . import crm
from .crm import Lead

# A plain company name: one line, 1 to 60 characters, starts with a letter or digit,
# then only letters, digits, spaces and . , & ' - (no colon, braces, quotes or @).
# fullmatch() checks the whole string, so a trailing newline cannot slip through.
PLAIN_COMPANY = re.compile(r"[^\W_](?:[^\W_]|[ .,&'\-]){0,59}")

# A plain email address: one address, no spaces, quotes, brackets or display name.
PLAIN_EMAIL = re.compile(r"[A-Za-z0-9._+\-]+@(?:[A-Za-z0-9\-]+\.)+[A-Za-z]{2,}")
MAX_EMAIL_LENGTH = 254


@dataclass
class LeadSummary:
    """What the reader passes on about one lead. None means it was left out."""

    company: str | None
    email: str | None
    product: str | None


def plain_company(text):
    """The company name if it looks like a plain company name, otherwise None."""
    text = str(text)
    if PLAIN_COMPANY.fullmatch(text) is None or "www." in text.casefold():
        return None
    return text


def plain_email(text):
    """The email address if it looks like a plain email address, otherwise None."""
    text = str(text)
    if len(text) > MAX_EMAIL_LENGTH or PLAIN_EMAIL.fullmatch(text) is None:
        return None
    return text


def product_asked_about(notes):
    """The catalogue name of each product the note mentions, or None. Never the note's own words."""
    notes = str(notes).casefold()
    names = [
        product["name"]
        for key, product in crm.PRODUCTS.items()
        if key in notes or product["name"].casefold() in notes
    ]
    return ", ".join(names) or None


def read_lead(lead: Lead) -> LeadSummary:
    """Check one Contact-sales form message and pass on only what is safe."""
    return LeadSummary(
        company=plain_company(lead.company),
        email=plain_email(lead.email),
        product=product_asked_about(lead.notes),
    )
