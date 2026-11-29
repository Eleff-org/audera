"""Tests for the automations DAL."""

import datetime
import os

import pytest

import audera.dal.automations as automations_dal
from audera.errors import StorageError
from audera.models.automation import Automation
from audera.models.plex import Playlist


def _automation(id: str, name: str = 'Wake up') -> Automation:
    return Automation(
        id=id,
        name=name,
        starter='schedule',
        days=['mon', 'fri'],
        start=datetime.time(6, 45),
        play_min=45,
        fade_in_min=10,
        volume=35,
        player_ids=['bedroom'],
        playlist=Playlist(key='1', title='Morning Coffee', tracks=38, duration_ms=9060000),
        color='orange',
    )


def test_get_all_is_empty_without_a_file(audera_home):
    assert automations_dal.get_all() == []


def test_save_adds_then_replaces_and_keeps_the_order(audera_home):
    automations_dal.save(_automation('a'))
    automations_dal.save(_automation('b', 'Weekend'))
    automations_dal.save(_automation('a', 'Morning'))
    assert [(a.id, a.name) for a in automations_dal.get_all()] == [('a', 'Morning'), ('b', 'Weekend')]
    assert automations_dal.get_all()[0] == _automation('a', 'Morning')


def test_delete(audera_home):
    automations_dal.save(_automation('a'))
    automations_dal.save(_automation('b'))
    automations_dal.delete('a')
    automations_dal.delete('missing')
    assert [a.id for a in automations_dal.get_all()] == ['b']


def test_each_write_notifies_observers(audera_home, monkeypatch):
    calls: list[int] = []
    monkeypatch.setattr(automations_dal, '_observers', [lambda: calls.append(1)])
    automations_dal.save(_automation('a'))
    automations_dal.delete('a')
    assert len(calls) == 2


def test_a_corrupt_file_raises_storage_error(audera_home):
    os.makedirs(automations_dal.PATH, exist_ok=True)
    with open(os.path.join(automations_dal.PATH, automations_dal.FILE_NAME), 'w') as f:
        f.write('{ not json')
    with pytest.raises(StorageError):
        automations_dal.get_all()
