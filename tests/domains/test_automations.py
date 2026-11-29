"""Tests for the automation rules: overlaps, the save rule, the next start and the colors."""

import datetime

import pytest

import audera.dal.automations as automations_dal
from audera.domains import automations
from audera.models.automation import COLORS, Automation
from audera.models.plex import Playlist


def _automation(id: str = 'a', **update) -> Automation:
    fields = dict(
        id=id,
        name=id.capitalize(),
        starter='schedule',
        days=['mon'],
        start=datetime.time(6, 45),
        play_min=45,
        volume=35,
        player_ids=['bedroom'],
        playlist=Playlist(key='1', title='Morning Coffee'),
        color='blue',
    )
    return Automation.model_validate({**fields, **update})


@pytest.mark.parametrize(
    ('a', 'b', 'days'),
    [
        pytest.param({}, {'start': datetime.time(7, 30)}, [], id='back-to-back'),
        pytest.param({}, {'start': datetime.time(7, 29)}, ['mon'], id='last-minute'),
        pytest.param({'start': datetime.time(7, 0)}, {}, ['mon'], id='b-plays-when-a-starts'),
        pytest.param({'days': ['mon', 'fri']}, {'days': ['fri']}, ['fri'], id='shared-day'),
        pytest.param({'days': ['tue']}, {}, [], id='other-day'),
        pytest.param(
            {'days': ['sun'], 'start': datetime.time(23, 30)},
            {'start': datetime.time(0, 10)},
            ['sun'],
            id='past-midnight-into-monday',
        ),
        pytest.param({'starter': 'manual', 'days': [], 'start': None}, {}, [], id='manual-never-overlaps'),
    ],
)
def test_overlaps(a, b, days):
    assert automations.overlaps(_automation('a', **a), _automation('b', **b)) == days


def test_validate_shows_the_overlap_notice():
    weekend = _automation('weekend', name='Weekend', days=['fri'])
    wake_up = _automation('wake', name='Wake up', days=['mon', 'fri'])
    with pytest.raises(ValueError, match=r'^Wake up overlaps Weekend on Fri\. Change the start or the days\.$'):
        automations.validate(wake_up, [weekend])


def test_validate_ignores_itself_and_automations_that_are_off():
    wake_up = _automation('wake')
    automations.validate(wake_up, [wake_up, _automation('other', enabled=False)])
    automations.validate(wake_up.model_copy(update={'enabled': False}), [_automation('other')])


@pytest.mark.parametrize(
    ('update', 'ok'),
    [
        pytest.param({'play_min': 20, 'fade_in_min': 10, 'fade_out_min': 10}, True, id='fades-fill-play-for'),
        pytest.param({'play_min': 20, 'fade_in_min': 15, 'fade_out_min': 10}, False, id='fades-longer'),
    ],
)
def test_validate_fades_must_fit_in_play_for(update, ok):
    a = _automation(**update)
    if ok:
        automations.validate(a, [])
    else:
        with pytest.raises(ValueError, match='longer than "Play for"'):
            automations.validate(a, [])


@pytest.mark.parametrize('update', [{'days': []}, {'start': None}])
def test_validate_a_schedule_needs_days_and_a_start(update):
    with pytest.raises(ValueError, match='Choose the days and the start.'):
        automations.validate(_automation(**update), [])


def test_next_start_finds_the_soonest_schedule_that_is_on():
    monday_7am = datetime.datetime(2026, 11, 30, 7, 0)
    wake_up = _automation('wake', days=['mon', 'tue'])  # 6:45: Monday's run already started
    weekend = _automation('weekend', days=['sat'], start=datetime.time(8, 30))
    off = _automation('off', days=['mon'], start=datetime.time(9, 0), enabled=False)
    manual = _automation('manual', starter='manual', days=[], start=None)

    assert automations.next_start([weekend, wake_up, off, manual], monday_7am) == (
        wake_up,
        datetime.datetime(2026, 12, 1, 6, 45),
    )
    assert automations.next_start([weekend], monday_7am) == (weekend, datetime.datetime(2026, 12, 5, 8, 30))
    assert automations.next_start([wake_up], datetime.datetime(2026, 11, 30, 6, 45)) == (
        wake_up,
        datetime.datetime(2026, 12, 1, 6, 45),
    )
    assert automations.next_start([off, manual], monday_7am) is None


def test_next_color_takes_the_first_free_color():
    assert automations.next_color([]) == 'blue'
    assert automations.next_color([_automation(color='blue'), _automation(color='red')]) == 'orange'
    assert automations.next_color([_automation(color=c) for c in COLORS]) == 'blue'


def test_turn_off_all(audera_home):
    automations_dal.save(_automation('a'))
    automations_dal.save(_automation('b', enabled=False))
    assert automations.any_enabled(automations_dal.get_all())
    automations.turn_off_all()
    assert not automations.any_enabled(automations_dal.get_all())
    assert [a.id for a in automations_dal.get_all()] == ['a', 'b']
