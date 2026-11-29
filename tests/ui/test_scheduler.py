"""Tests for the scheduler: each tick sends the run steps through the command queue.

`tests/domains/test_automations_run.py` covers the steps themselves.
"""

import datetime
import logging

import pytest

from audera.dal import automations as automations_dal
from audera.domains.automations import run
from audera.ui.streamer import commands, scheduler


@pytest.fixture(autouse=True)
async def _command_queue(monkeypatch):
    q = commands.CommandQueue()
    q.start()
    monkeypatch.setattr(commands, '_queue', q)
    yield
    await q.stop()


async def test_a_tick_runs_the_steps_for_now(audera_home, monkeypatch):
    calls = []
    monkeypatch.setattr(run, 'tick', lambda now, snap, plexamp, plex: calls.append(now))
    now = datetime.datetime(2026, 11, 30, 6, 45)
    await scheduler.tick(now)
    assert calls == [now]


async def test_a_tick_logs_and_skips_when_audera_cannot_read_the_automations(audera_home, caplog):
    """#112: the scheduler does not stop, and the next tick tries again."""
    with open(f'{automations_dal.PATH}/{automations_dal.FILE_NAME}', 'w') as f:
        f.write('{"automations": [')
    with caplog.at_level(logging.WARNING, logger=scheduler.__name__):
        await scheduler.tick(datetime.datetime(2026, 11, 30, 6, 45))
    assert 'The scheduler skips a tick' in caplog.text
