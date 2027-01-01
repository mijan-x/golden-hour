"""Keeps personal details out of logs and out of what others may see."""

from __future__ import annotations

import logging
import re

# Bangladeshi mobile numbers, in Latin or Bangla digits, and the city's 01XXX-110234 form.
_PHONE = re.compile(
    r"(?:\+?(?:88|৮৮))?[0০][1১](?:[0-9০-৯]{3}|X{3})[-\s]?[0-9০-৯]{6}(?![0-9০-৯])", re.IGNORECASE
)


def hide_phones(text: str) -> str:
    return _PHONE.sub("[phone hidden]", text)


def mask_account(account: str) -> str:
    return f"{account[:3]}••{account[-2:]}" if len(account) > 5 else account


class HidePhones(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg, record.args = hide_phones(record.getMessage()), ()
        if record.exc_info:  # an error can quote the message that caused it
            record.exc_text = hide_phones(logging.Formatter().formatException(record.exc_info))
        return True
