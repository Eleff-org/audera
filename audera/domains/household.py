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

Another browser can change the passcode at any moment, so `set_passcode` and `turn_off_passcode` check
the passcode and act on it in one step. The web app sends both to the command queue, which runs one
command at a time. A cookie value comes from the same hash that Audera checked or saved.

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


def _stored_hash() -> str:
    """Returns the stored passcode hash, or `''` when no passcode is set."""
    return settings_dal.get().passcode_hash if settings_dal.exists() else ''


def is_valid(digits: str) -> bool:
    """Returns `True` when `digits` is 4 to 8 digits, as a passcode must be."""
    return bool(_DIGITS.fullmatch(digits))


def has_passcode() -> bool:
    """Returns `True` when a household passcode is set."""
    return bool(_stored_hash())


def check_passcode(digits: str) -> str | None:
    """Returns the cookie value of the passcode that `digits` match, or `None` when they do not match.

    Any digits match when no passcode is set.
    """
    stored = _stored_hash()
    if stored:
        salt, digest = (bytes.fromhex(part) for part in stored.split(':'))
        if not hmac.compare_digest(digest, _hash(digits, salt)):
            return None
    return browser_token(stored)


def browser_token(passcode_hash: str) -> str:
    """Returns the cookie value of a browser that entered the passcode. A new passcode changes the value."""
    return hmac.new(passcode_hash.encode(), b'browser', 'sha256').hexdigest()


def is_open_to(token: str) -> bool:
    """Returns `True` when no passcode is set, or when `token` comes from the current passcode."""
    stored = _stored_hash()
    return not stored or hmac.compare_digest(token.encode(), browser_token(stored).encode())


def set_passcode(digits: str, current: str = '') -> str | None:
    """Saves `digits` as the household passcode when `current` matches the old one, and returns the new cookie value.

    Returns `None`, and saves nothing, when `current` does not match (see `check_passcode`).

    Raises:
        ValueError: When `digits` is not 4 to 8 digits.
    """
    if check_passcode(current) is None:
        return None
    if not is_valid(digits):
        raise ValueError('The passcode must have 4 to 8 digits.')
    salt = os.urandom(16)
    settings = settings_dal.get()
    settings.passcode_hash = f'{salt.hex()}:{_hash(digits, salt).hex()}'
    settings_dal.save(settings)
    return browser_token(settings.passcode_hash)


def turn_off_passcode(digits: str) -> bool:
    """Removes the household passcode when `digits` match it, and returns `False` when they do not."""
    if check_passcode(digits) is None:
        return False
    reset_passcode()
    return True


def reset_passcode() -> bool:
    """Removes the household passcode without a check, and returns `False` when none was set."""
    if not has_passcode():
        return False
    settings = settings_dal.get()
    settings.passcode_hash = ''
    settings_dal.save(settings)
    return True
