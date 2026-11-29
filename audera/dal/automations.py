"""Automations configuration-layer"""

import json
import logging
import os
from typing import Callable, Union

from pydantic import ValidationError

from audera import io
from audera.dal import path
from audera.errors import StorageError
from audera.models.automation import Automation

logger = logging.getLogger(__name__)

PATH: Union[str, os.PathLike] = path.HOME
FILE_NAME: str = 'automations.json'

_observers: list[Callable[[], None]] = []


def on_change(callback: Callable[[], None]) -> None:
    """Registers a callback invoked after each write."""
    _observers.append(callback)


def _notify_observers() -> None:
    for cb in _observers:
        try:
            cb()
        except Exception:
            logger.exception('automations observer failed')


def get_all() -> list[Automation]:
    """Returns every automation in the order that the user added them, or `[]` when none is saved.

    Raises
    ------
    `audera.errors.StorageError`
        When the file cannot be read or holds invalid data.
    """
    file_path = os.path.join(PATH, FILE_NAME)
    if not os.path.isfile(file_path):
        return []
    try:
        with open(file_path, 'r') as f:
            return [Automation.model_validate(item) for item in json.load(f)['automations']]
    except (OSError, ValueError, KeyError, ValidationError) as exc:
        raise StorageError('Unable to read automations [%s]: %s' % (file_path, exc)) from exc


def save_all(automations: list[Automation]) -> None:
    """Replaces every automation with `automations`.

    Parameters
    ----------
    automations: `list[audera.models.automation.Automation]`
        The automations to keep, in order.
    """
    data = {'automations': [a.model_dump(mode='json') for a in automations]}
    io.write_text(os.path.join(PATH, FILE_NAME), json.dumps(data, indent=2))
    _notify_observers()


def save(automation: Automation) -> None:
    """Adds `automation`, or replaces the automation with the same id."""
    automations = get_all()
    ids = [a.id for a in automations]
    if automation.id in ids:
        automations[ids.index(automation.id)] = automation
    else:
        automations.append(automation)
    save_all(automations)


def delete(id: str) -> None:
    """Deletes the automation with `id`, if it exists."""
    save_all([a for a in get_all() if a.id != id])
