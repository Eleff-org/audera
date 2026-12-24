"""Tests for the steps of a run, with fake Snapserver, PlexAmp and Plex clients.

`_Snap` follows what Snapserver 0.31 does on `Group.SetClients`: each client that a group loses
gets a new group of its own on the group's stream, and a group that a client leaves empty goes.
"""

import datetime
import itertools

import httpx
import pytest

import audera.dal.automations as automations_dal
from audera.domains.automations import run
from audera.models.automation import Automation, Run
from audera.models.player import Group, Player
from audera.models.plex import Playlist, PlayQueue, PlexServer

_START = datetime.datetime(2026, 11, 30, 6, 45)  # a Monday


class _Snap:
    def __init__(self, layout: dict[str, tuple[str, list[str]]], status: dict[str, str] | None = None):
        self.groups = {
            gid: Group(id=gid, name='', stream_id=stream, client_ids=list(ids)) for gid, (stream, ids) in layout.items()
        }
        self.muted: dict[str, bool] = {}
        self.status = status or {'AirPlay': 'idle', 'Spotify': 'playing', 'PlexAmp': 'playing'}
        self._ids = itertools.count(1)

    def _group_of(self, client_id: str) -> Group:
        return next(g for g in self.groups.values() if client_id in g.client_ids)

    def stream_of(self, client_id: str) -> str:
        return self._group_of(client_id).stream_id

    def get_groups(self) -> list[Group]:
        return [g.model_copy(deep=True) for g in self.groups.values()]

    def get_clients(self) -> list[Player]:
        return [
            Player(id=c, host='', port=0, connected=True, group_id=g.id, muted=self.muted.get(c, False))
            for g in self.groups.values()
            for c in g.client_ids
        ]

    def get_stream_status(self) -> dict[str, str]:
        return self.status

    def set_group_clients(self, group_id: str, client_ids: list[str]) -> dict:
        group = self.groups[group_id]
        for c in [c for c in group.client_ids if c not in client_ids]:
            group.client_ids.remove(c)
            new = f'new{next(self._ids)}'
            self.groups[new] = Group(id=new, name='', stream_id=group.stream_id, client_ids=[c])
        for c in [c for c in client_ids if c not in group.client_ids]:
            old = self._group_of(c)
            old.client_ids.remove(c)
            if not old.client_ids:
                del self.groups[old.id]
            group.client_ids.append(c)
        return {'server': {}}

    def set_group_stream(self, group_id: str, stream_id: str) -> dict:
        self.groups[group_id].stream_id = stream_id
        return {}

    def set_client_volume(self, client_id: str, percent: int, muted: bool = False) -> dict:
        self.muted[client_id] = muted
        return {}


class _PlexAmp:
    def __init__(self, volume: int | None = 28, fail: bool = False):
        self.volume, self.fail = volume, fail
        self.volumes: list[int] = []
        self.played: PlayQueue | None = None
        self.paused = False

    def _check(self) -> None:
        if self.fail:
            raise httpx.ConnectError('PlexAmp is off')

    def get_volume(self) -> int | None:
        self._check()
        return self.volume

    def set_volume(self, percent: int) -> None:
        self._check()
        self.volume = percent
        self.volumes.append(percent)

    def play_playlist(self, server: PlexServer, queue: PlayQueue) -> None:
        self._check()
        self.played = queue

    def pause(self) -> None:
        self._check()
        self.paused = True


class _Plex:
    def __init__(self):
        self.shuffles: list[bool] = []

    def server(self) -> PlexServer:
        return PlexServer(name='S', uri='https://plex.example:32400', access_token='t', machine_id='m')

    def create_play_queue(self, server: PlexServer, playlist: Playlist, shuffle: bool) -> PlayQueue:
        self.shuffles.append(shuffle)
        return PlayQueue(id=7, first_key=f'/library/metadata/{playlist.key}')


def _automation(**update) -> Automation:
    fields = dict(
        id='wake',
        name='Wake up',
        starter='schedule',
        days=['mon'],
        start=datetime.time(6, 45),
        play_min=30,
        fade_in_min=10,
        fade_out_min=5,
        volume=40,
        player_ids=['bedroom', 'kitchen'],
        playlist=Playlist(key='11', title='Morning Coffee'),
        color='orange',
    )
    return Automation.model_validate({**fields, **update})


@pytest.fixture
def house(audera_home):
    """Bedroom on AirPlay, Kitchen on Spotify, Office on PlexAmp, and a saved Wake up."""
    automations_dal.save(_automation())
    snap = _Snap({'g1': ('AirPlay', ['bedroom']), 'g2': ('Spotify', ['kitchen']), 'g3': ('PlexAmp', ['office'])})
    return snap, _PlexAmp(), _Plex()


def _at(minutes: float) -> datetime.datetime:
    return _START + datetime.timedelta(minutes=minutes)


def _wake() -> Automation:
    return automations_dal.get_all()[0]


def test_a_schedule_starts_at_its_time(house):
    snap, plexamp, plex = house
    run.tick(_at(-0.1), snap, plexamp, plex)
    assert _wake().run is None

    run.tick(_at(0), snap, plexamp, plex)

    wake = _wake()
    assert wake.run is not None
    assert (wake.run.state, wake.run.started_at, wake.run.previous_volume) == ('playing', _START, 28)
    assert wake.run.previous_streams == {'bedroom': 'AirPlay', 'kitchen': 'Spotify'}
    assert snap.stream_of('bedroom') == snap.stream_of('kitchen') == 'PlexAmp'
    assert snap._group_of('bedroom') is snap._group_of('kitchen')
    assert wake.run.muted_ids == ['office'] and snap.muted['office'] is True
    assert plexamp.played == PlayQueue(id=7, first_key='/library/metadata/11')
    assert plexamp.volumes == [0, 0]


@pytest.mark.parametrize('shuffle', [False, True])
def test_the_start_plays_the_playlist_in_random_order_when_the_automation_shuffles(house, shuffle):
    snap, plexamp, plex = house
    automations_dal.save(_wake().model_copy(update={'shuffle': shuffle}))
    run.tick(_at(0), snap, plexamp, plex)
    assert plex.shuffles == [shuffle]


def test_the_volume_follows_the_fades(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    for minute in (5, 10, 20, 27.5):
        run.tick(_at(minute), snap, plexamp, plex)
    assert plexamp.volumes[2:] == [20, 40, 40, 20]


def test_the_end_puts_everything_back(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    run.tick(_at(30), snap, plexamp, plex)

    assert _wake().run is None
    assert plexamp.paused and plexamp.volume == 28
    assert snap.muted['office'] is False
    assert (snap.stream_of('bedroom'), snap.stream_of('kitchen'), snap.stream_of('office')) == ('AirPlay', 'Spotify', 'PlexAmp')
    assert snap._group_of('bedroom') is not snap._group_of('kitchen')


def test_a_muted_chosen_player_plays_and_is_muted_again_at_the_end(house):
    snap, plexamp, plex = house
    snap.muted['kitchen'] = True
    run.tick(_at(0), snap, plexamp, plex)
    assert snap.muted['kitchen'] is False

    run.tick(_at(30), snap, plexamp, plex)
    assert snap.muted['kitchen'] is True


def test_a_player_muted_on_plexamp_before_the_start_is_kept_muted_after_the_end(house):
    snap, plexamp, plex = house
    snap.muted['office'] = True
    run.tick(_at(0), snap, plexamp, plex)
    wake = _wake()
    assert wake.run is not None and (wake.run.muted_ids, wake.run.silent_ids) == ([], ['office'])

    run.tick(_at(30), snap, plexamp, plex)
    assert snap.muted['office'] is True


def test_a_player_stays_on_plexamp_when_its_stream_no_longer_runs(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    del snap.status['Spotify']
    run.tick(_at(30), snap, plexamp, plex)
    assert (snap.stream_of('bedroom'), snap.stream_of('kitchen')) == ('AirPlay', 'PlexAmp')


def test_turning_the_automation_off_ends_the_run(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    automations_dal.save(_wake().model_copy(update={'enabled': False}))
    run.tick(_at(1), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_a_restart_continues_the_run_at_the_volume_for_that_minute(house):
    """The run is in automations.json, so a new process picks it up at the next tick."""
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    plexamp.volumes, plexamp.played = [], None
    run.tick(_at(5), snap, plexamp, plex)
    assert plexamp.volumes == [20]
    assert plexamp.played is None


def test_a_restart_during_the_start_finishes_the_start(house):
    """A run saved as 'starting' keeps the streams it saved, not the PlexAmp that the players moved to."""
    snap, plexamp, plex = house
    saved = Run(started_at=_START, previous_streams={'bedroom': 'AirPlay', 'kitchen': 'Spotify'}, previous_volume=28)
    automations_dal.save(_wake().model_copy(update={'run': saved}))
    snap.groups['g1'].stream_id = 'PlexAmp'

    run.tick(_at(1), snap, plexamp, plex)

    wake = _wake()
    assert wake.run is not None and wake.run.state == 'playing'
    assert wake.run.previous_streams == {'bedroom': 'AirPlay', 'kitchen': 'Spotify'}
    assert plexamp.played is not None
    run.tick(_at(30), snap, plexamp, plex)
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_a_schedule_does_not_start_while_a_manual_automation_plays(house):
    snap, plexamp, plex = house
    manual = _automation(id='wind', name='Wind down', starter='manual', days=[], start=None, player_ids=['office'])
    automations_dal.save(manual.model_copy(update={'run': Run(started_at=_at(-5), state='playing')}))
    run.tick(_at(0), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_plexamp_off_still_ends_the_run(house):
    """PlexAmp turns off with every automation. The end puts the players back without PlexAmp."""
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    automations_dal.save(_wake().model_copy(update={'enabled': False}))
    plexamp.fail = True
    run.tick(_at(1), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('kitchen') == 'Spotify'


def test_a_schedule_does_not_start_after_its_first_minute(house):
    snap, plexamp, plex = house
    run.tick(_at(1.5), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_a_schedule_that_comes_due_while_another_plays_does_not_start_later(house):
    """Wind down plays from 6:40 and the user turns it off at 6:57. Wake up does not play that day."""
    snap, plexamp, plex = house
    wind = _automation(id='wind', name='Wind down', starter='manual', days=[], start=None, player_ids=['office'])
    automations_dal.save(wind)
    run.start('wind', _at(-5), snap, plexamp, plex)
    run.tick(_at(0), snap, plexamp, plex)
    wind = next(a for a in automations_dal.get_all() if a.id == 'wind')
    automations_dal.save(wind.model_copy(update={'enabled': False}))
    for minute in (12, 13):
        run.tick(_at(minute), snap, plexamp, plex)
    assert all(a.run is None for a in automations_dal.get_all())
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_a_failed_schedule_start_puts_the_players_back_and_tries_again_in_its_first_minute(house):
    snap, plexamp, plex = house
    server = plex.server
    plex.server = lambda: (_ for _ in ()).throw(LookupError('no server'))
    run.tick(_at(0), snap, plexamp, plex)
    assert _wake().run is None
    assert (snap.stream_of('bedroom'), snap.stream_of('kitchen')) == ('AirPlay', 'Spotify')
    assert snap.muted['office'] is False

    plex.server = server
    run.tick(_at(0.5), snap, plexamp, plex)
    wake = _wake()
    assert wake.run is not None and wake.run.state == 'playing'
    assert wake.run.previous_streams == {'bedroom': 'AirPlay', 'kitchen': 'Spotify'}


def test_a_failed_schedule_start_after_its_first_minute_does_not_play_that_day(house):
    snap, plexamp, plex = house
    server = plex.server
    plex.server = lambda: (_ for _ in ()).throw(LookupError('no server'))
    for minute in (0, 0.5, 1):
        run.tick(_at(minute), snap, plexamp, plex)
    plex.server = server
    run.tick(_at(1.5), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_start_plays_a_manual_automation(house):
    snap, plexamp, plex = house
    automations_dal.save(_wake().model_copy(update={'starter': 'manual', 'days': [], 'start': None}))
    run.start('wake', _at(0), snap, plexamp, plex)
    assert _wake().run is not None
    assert snap.stream_of('bedroom') == 'PlexAmp'


def test_start_shows_the_notice_when_another_automation_plays(house):
    snap, plexamp, plex = house
    automations_dal.save(_automation(id='wind', name='Wind down', starter='manual', days=[], start=None))
    run.tick(_at(0), snap, plexamp, plex)
    with pytest.raises(ValueError, match='Wake up plays until 7:15 AM'):
        run.start('wind', _at(1), snap, plexamp, plex)


def test_a_failed_manual_start_puts_everything_back(house):
    snap, plexamp, plex = house
    automations_dal.save(_wake().model_copy(update={'starter': 'manual', 'days': [], 'start': None}))

    plex.server = lambda: (_ for _ in ()).throw(LookupError('no server'))
    with pytest.raises(LookupError):
        run.start('wake', _at(0), snap, plexamp, plex)
    assert _wake().run is None
    assert snap.stream_of('bedroom') == 'AirPlay'


@pytest.mark.parametrize('player_id', ['kitchen', 'office'])
def test_a_released_player_leaves_the_run_and_stays_where_it_is(house, player_id):
    """A run player leaves the run's group, and a muted player stays muted, until the user changes it."""
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    run.release(player_id, snap)

    wake = _wake()
    assert wake.run is not None and player_id in wake.run.released_ids
    assert snap.muted.get(player_id, False) is (player_id == 'office')
    if player_id == 'kitchen':
        assert snap._group_of('kitchen') is not snap._group_of('bedroom')
    run.tick(_at(30), snap, plexamp, plex)
    assert snap.stream_of(player_id) == 'PlexAmp'
    assert snap.muted.get(player_id, False) is (player_id == 'office')
    assert snap.stream_of('bedroom') == 'AirPlay'


def test_a_player_that_joins_plexamp_during_the_run_stays_there_at_the_end(house):
    snap, plexamp, plex = house
    snap.groups['g4'] = Group(id='g4', name='', stream_id='Spotify', client_ids=['study'])
    run.tick(_at(0), snap, plexamp, plex)
    snap.set_group_stream('g4', 'PlexAmp')
    run.tick(_at(15), snap, plexamp, plex)
    assert snap.muted.get('study', False) is False

    run.tick(_at(30), snap, plexamp, plex)
    assert (snap.stream_of('study'), snap.muted.get('study', False)) == ('PlexAmp', False)
    assert (snap.stream_of('bedroom'), snap.stream_of('kitchen')) == ('AirPlay', 'Spotify')


def test_a_player_that_is_not_in_use_does_not_change_the_run(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    run.release('study', snap)
    wake = _wake()
    assert wake.run is not None and wake.run.released_ids == []


def test_a_player_that_connects_late_joins_the_run(house):
    snap, plexamp, plex = house
    automations_dal.save(_wake().model_copy(update={'player_ids': ['bedroom', 'kitchen', 'study']}))
    run.tick(_at(0), snap, plexamp, plex)
    snap.groups['g4'] = Group(id='g4', name='', stream_id='Spotify', client_ids=['study'])

    run.tick(_at(1), snap, plexamp, plex)

    wake = _wake()
    assert wake.run is not None and wake.run.previous_streams['study'] == 'Spotify'
    assert snap._group_of('study') is snap._group_of('bedroom')
    assert snap.stream_of('study') == 'PlexAmp'
    run.tick(_at(30), snap, plexamp, plex)
    assert snap.stream_of('study') == 'Spotify'


def test_a_released_player_that_is_offline_leaves_the_run(house):
    snap, plexamp, plex = house
    run.tick(_at(0), snap, plexamp, plex)
    snap._group_of('kitchen').client_ids.remove('kitchen')

    run.release('kitchen', snap)

    wake = _wake()
    assert wake.run is not None and 'kitchen' in wake.run.released_ids


def test_the_end_sets_the_automation_volume_when_plexamp_gave_none(house):
    snap, plexamp, plex = house
    plexamp.volume = None
    run.tick(_at(0), snap, plexamp, plex)
    run.tick(_at(30), snap, plexamp, plex)
    assert plexamp.volume == 40


def test_a_second_start_does_nothing(house):
    snap, plexamp, plex = house
    automations_dal.save(_wake().model_copy(update={'starter': 'manual', 'days': [], 'start': None}))
    run.start('wake', _at(0), snap, plexamp, plex)
    plexamp.played = None
    run.start('wake', _at(0), snap, plexamp, plex)
    assert plexamp.played is None
