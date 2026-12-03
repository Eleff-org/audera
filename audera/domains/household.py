"""The household passcode: the digits that Audera asks for before a change to an automation or a player in use.

The passcode is a lock against changes by accident, not security. Audera has no accounts, so the
passcode takes the place of roles. Anyone on the network can still move a player through
Snapserver's JSON-RPC port, or edit `~/.audera` over SSH. A four-digit passcode has 10,000 values,
and the web app does not limit the number of tries; this is acceptable for a lock against accidents.

Audera asks for the passcode once on a page: to open the Automations page, or to change a player
in use on the Players tab (which also lets the Sources tab turn off PlexAmp). Nothing else on that
page asks again until the page reloads, and the unlock changes no player.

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
