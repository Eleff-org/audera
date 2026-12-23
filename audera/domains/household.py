"""The household passcode: the digits that Audera asks for before the web app opens.

The passcode is optional, and off by default. When a passcode is set, Audera asks for it when a
browser opens a page of the web app, and then not again in that browser for 12 hours. Nothing
inside the web app asks again, except a change to the passcode itself.

The passcode is a lock against changes by accident, not security. Audera has no accounts, so the
passcode takes the place of roles. Anyone on the network can still move a player through
Snapserver's JSON-RPC port, or edit `~/.audera` over SSH. A four-digit passcode has 10,000 values,
and the web app does not limit the number of tries; this is acceptable for a lock against accidents.

The browser keeps `browser_token` in a cookie (`audera.ui.components.passcode.remember`), and each
page compares the cookie with `is_open_to`. The token comes from the stored hash, so Audera stores
nothing for each browser, a new passcode ends every old cookie, and a restart ends none. The token
is an HMAC, so that no browser holds a part of the hash.

Audera stores a salted scrypt hash in `Settings.passcode_hash` (`salt:digest` in hex), never the
digits, and compares hashes with `hmac.compare_digest`. `check_passcode` is the one passcode rule.
The device owner removes a forgotten passcode with `audera streamer passcode reset`; the web app has
no "forgot passcode" path, because a reset in the web app would open the lock to anyone.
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


def browser_token() -> str:
    """Returns the cookie value of a browser that entered the passcode. A new passcode changes the value."""
    return hmac.new(settings_dal.get().passcode_hash.encode(), b'browser', 'sha256').hexdigest()


def is_open_to(token: str) -> bool:
    """Returns `True` when no passcode is set, or when `token` comes from the current passcode."""
    return not has_passcode() or hmac.compare_digest(token.encode(), browser_token().encode())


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
