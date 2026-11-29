"""Scheduler: plays the automations.

Every 5 s, the scheduler sends `domains.automations.run.tick` through the command queue, so the
steps of a run never interleave with a write from a page. The steps save each start and end
through `dal.automations`, whose observers refresh every connected page.

Singleton, following ``commands.py``'s pattern: ``start()`` creates the loop task, ``stop()``
cancels it.
"""

import asyncio
import datetime
import logging

from audera.clients.plex import PlexClient
from audera.dal import plex as plex_dal
from audera.domains.automations import run
from audera.errors import StorageError
from audera.ui.streamer import commands
from audera.ui.streamer.pages._clients import _load_settings, _plexamp, _snapserver

logger = logging.getLogger(__name__)

INTERVAL = 5.0

_task: asyncio.Task | None = None


async def tick(now: datetime.datetime) -> None:
    """Does the steps that are due at `now`. A tick that cannot read the automations logs and does nothing."""
    settings = await asyncio.to_thread(_load_settings)
    plex = PlexClient(await asyncio.to_thread(plex_dal.get_token) or '')
    try:
        await commands.get().submit(run.tick, now, _snapserver(settings), _plexamp(settings), plex)
    except StorageError as exc:
        logger.warning('The scheduler skips a tick: %s', exc)


async def _run() -> None:
    while True:
        try:
            await tick(datetime.datetime.now())
        except Exception:
            logger.exception('A scheduler tick failed')
        await asyncio.sleep(INTERVAL)


def start() -> None:
    global _task
    _task = asyncio.get_event_loop().create_task(_run())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None
