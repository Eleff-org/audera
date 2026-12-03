"""Tests for the automation rules: overlaps, the save rule, the next start, the colors, the fades and the players in use."""

import datetime
import json
import os

import pytest

import audera.dal.automations as automations_dal
from audera.domains import automations
from audera.domains.automations import timeline
from audera.models.automation import COLORS, Automation, Run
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


def test_clock_shows_am_and_pm():
    assert [automations.clock(datetime.time(h, m)) for h, m in [(0, 5), (6, 45), (12, 0), (18, 30)]] == [
        '12:05 AM',
        '6:45 AM',
        '12:00 PM',
        '6:30 PM',
    ]


_MON = datetime.datetime(2026, 11, 30)  # a Monday


@pytest.mark.parametrize(
    ('update', 'now', 'start'),
    [
        pytest.param({}, _MON.replace(hour=6, minute=44), None, id='before'),
        pytest.param({}, _MON.replace(hour=6, minute=45), _MON.replace(hour=6, minute=45), id='at-the-start'),
        pytest.param({}, _MON.replace(hour=7, minute=29, second=59), _MON.replace(hour=6, minute=45), id='last-second'),
        pytest.param({}, _MON.replace(hour=7, minute=30), None, id='at-the-end'),
        pytest.param({'enabled': False}, _MON.replace(hour=7), None, id='off'),
        pytest.param({'starter': 'manual', 'days': [], 'start': None}, _MON.replace(hour=7), None, id='manual'),
        pytest.param(
            {'days': ['sun'], 'start': datetime.time(23, 30)},
            _MON.replace(hour=0, minute=10),
            _MON - datetime.timedelta(minutes=30),
            id='past-midnight',
        ),
    ],
)
def test_due(update, now, start):
    assert timeline.due(_automation(**update), now) == start


@pytest.mark.parametrize(
    ('minute', 'level'),
    [(0, 0.0), (5, 0.5), (10, 1.0), (30, 1.0), (40, 0.5), (45, 0.0), (50, 0.0)],
)
def test_gain_rises_over_the_fade_in_and_falls_over_the_fade_out(minute, level):
    a = _automation(fade_in_min=10, fade_out_min=10)
    assert timeline.gain(a, _MON, _MON + datetime.timedelta(minutes=minute)) == level


def test_gain_without_fades_is_full():
    assert timeline.gain(_automation(), _MON, _MON) == 1.0


def _playing(id: str = 'wake', **update) -> Automation:
    run = Run(
        started_at=_MON.replace(hour=6, minute=45),
        previous_streams={'bedroom': 'AirPlay', 'kitchen': 'PlexAmp'},
        muted_ids=['office'],
        silent_ids=['garage'],
        released_ids=['kitchen'],
    )
    return _automation(id, name='Wake up', run=run, **update)


def test_players_in_use_are_the_players_in_the_run_and_the_muted_players_until_they_leave():
    """Garage was muted on PlexAmp before the start, and is in use too."""
    in_use = automations.players_in_use([_automation('idle'), _playing()])
    assert {player_id: a.id for player_id, a in in_use.items()} == {'bedroom': 'wake', 'office': 'wake', 'garage': 'wake'}


def test_check_start_shows_the_notice_when_another_automation_plays():
    wind_down = _automation('wind', name='Wind down', starter='manual', days=[], start=None)
    automations.check_start([wind_down], wind_down)
    with pytest.raises(ValueError, match=r'^Wake up plays until 7:30 AM\. Start Wind down after Wake up ends\.$'):
        automations.check_start([wind_down, _playing()], wind_down)


def test_an_automation_without_a_run_loads_from_an_old_file(audera_home):
    """An automations.json from before runs has no `run`, and still loads."""
    old = _automation().model_dump(mode='json', exclude={'run'})
    with open(os.path.join(automations_dal.PATH, automations_dal.FILE_NAME), 'w') as f:
        json.dump({'automations': [old]}, f)
    assert automations_dal.get_all()[0].run is None
