"""Reading the time formats the feeds use, all to epoch seconds."""

import email.utils
from datetime import datetime, timezone


def iso(text):
    """ISO 8601, with an offset or Z; a time with neither is taken as UTC.
    None when it cannot be read."""
    if not text:
        return None
    text = str(text).strip().replace(" ", "T", 1)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def rfc822(text):
    """An RSS date such as 'Sat, 07 Nov 2026 23:36:33 GMT'. None when it
    cannot be read."""
    if not text:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(str(text).strip())
    except (TypeError, ValueError, IndexError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def any_time(text):
    """Whichever of the two a feed used."""
    return iso(text) or rfc822(text)
