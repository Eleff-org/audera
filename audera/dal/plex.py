"""Plex account token configuration-layer"""

import json
import logging
import os
from typing import Callable, Optional, Union

from audera import io
from audera.dal import path

PATH: Union[str, os.PathLike] = path.HOME
FILE_NAME: str = 'plex.json'

logger = logging.getLogger(__name__)

_observers: list[Callable[[], None]] = []


def on_change(callback: Callable[[], None]) -> None:
    """Registers a callback invoked after each token save."""
    _observers.append(callback)


def _notify_observers() -> None:
    for cb in _observers:
        try:
            cb()
        except Exception:
            logger.exception('plex observer failed')


def get_token() -> Optional[str]:
    """Returns the Plex account token, or `None` when the user has not connected Plex."""
    try:
        with open(os.path.join(PATH, FILE_NAME), 'r') as f:
            return json.load(f)['token'] or None
    except (OSError, ValueError, KeyError):
        return None


def save_token(token: str) -> None:
    """Saves the Plex account token to `~/.audera/plex.json`, readable by its owner only."""
    io.write_text(os.path.join(PATH, FILE_NAME), json.dumps({'token': token}, indent=2), mode=0o600)
    _notify_observers()
