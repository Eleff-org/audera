"""The household passcode: the digits that Audera asks for before a change to an automation.

The passcode is a lock against changes by accident, not security (ADR 007). Audera stores a salted
scrypt hash in `Settings.passcode_hash`, never the digits.
"""

import hashlib
import hmac
import os
import re

from audera.dal import settings as settings_dal

_DIGITS = re.compile(r'[0-9]{4,8}')


def _hash(digits: str, salt: bytes) -> bytes:
    return hashlib.scrypt(digits.encode(), salt=salt, n=2**14, r=8, p=1)


def has_passcode() -> bool:
    """Returns `True` when a household passcode is set."""
    return settings_dal.exists() and bool(settings_dal.get().passcode_hash)


def check_passcode(digits: str) -> bool:
    """Returns `True` when `digits` match the household passcode. Always `False` when none is set."""
    if not has_passcode():
        return False
    salt, digest = (bytes.fromhex(part) for part in settings_dal.get().passcode_hash.split(':'))
    return hmac.compare_digest(digest, _hash(digits, salt))


def set_passcode(digits: str) -> None:
    """Saves `digits` as the household passcode.

    Raises:
        ValueError: When `digits` is not 4 to 8 digits.
    """
    if not _DIGITS.fullmatch(digits):
        raise ValueError('The passcode must have 4 to 8 digits.')
    salt = os.urandom(16)
    settings = settings_dal.get()
    settings.passcode_hash = f'{salt.hex()}:{_hash(digits, salt).hex()}'
    settings_dal.save(settings)


def reset_passcode() -> bool:
    """Removes the household passcode, and returns `False` when none was set."""
    if not has_passcode():
        return False
    settings = settings_dal.get()
    settings.passcode_hash = ''
    settings_dal.save(settings)
    return True
