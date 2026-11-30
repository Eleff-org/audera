import re
import xml.etree.ElementTree
from pathlib import Path

import respx
from httpx import Response

from audera.clients import PlexAmpClient
from audera.models.plex import PlayQueue, PlexServer
from audera.models.stream import Stream

_BASE = 'http://127.0.0.1:32500'
_CLIENT = PlexAmpClient('127.0.0.1', 32500)

_FIXTURES = Path(__file__).parent.parent / 'fixtures' / 'plexamp'

_TIMELINE_ACTIVE = (_FIXTURES / 'timeline_active.xml').read_text()
_TIMELINE_IDLE = (_FIXTURES / 'timeline_idle.xml').read_text()


@respx.mock
def test_get_now_playing_active():
    respx.get(re.compile(r'.*/player/timeline/poll.*')).mock(return_value=Response(200, text=_TIMELINE_ACTIVE))
    # Derive expectations from the fixture so a regenerated `timeline_active.xml` (see
    # tests/fixtures/plexamp/README.md) doesn't require hand-editing pinned literals; the
    # assertions still catch a client transform bug (wrong field mapping, dropped em-dash).
    root = xml.etree.ElementTree.fromstring(_TIMELINE_ACTIVE)
    timeline = root.find('./Timeline[@type="music"]')
    assert timeline is not None, 'fixture is missing its music <Timeline>'
    track = timeline.find('./Track')
    assert track is not None, 'active fixture is missing its <Track>'

    result = _CLIENT.get_now_playing()
    assert isinstance(result, Stream)
    assert result.id == track.get('ratingKey')
    assert result.name == track.get('parentTitle')
    assert result.current_track == f'{track.get("grandparentTitle")} — {track.get("title")}'
    assert result.status == ('playing' if timeline.get('state') == 'playing' else 'paused')


@respx.mock
def test_get_now_playing_idle():
    respx.get(re.compile(r'.*/player/timeline/poll.*')).mock(return_value=Response(200, text=_TIMELINE_IDLE))
    result = _CLIENT.get_now_playing()
    assert result is None


@respx.mock
def test_play():
    route = respx.get(re.compile(r'.*/player/playback/play.*')).mock(return_value=Response(200))
    _CLIENT.play(machine_id='my-machine')
    assert route.called
    request = route.calls.last.request
    assert 'my-machine' in str(request.url)


@respx.mock
def test_pause():
    route = respx.get(re.compile(r'.*/player/playback/pause.*')).mock(return_value=Response(200))
    _CLIENT.pause(machine_id='my-machine')
    assert route.called


@respx.mock
def test_skip():
    route = respx.get(re.compile(r'.*/player/playback/skipNext.*')).mock(return_value=Response(200))
    _CLIENT.skip(machine_id='my-machine')
    assert route.called


def test_get_volume():
    """The volume comes from the music timeline that `get_now_playing` polls."""
    with respx.mock:
        respx.get(re.compile(r'.*/player/timeline/poll.*')).mock(return_value=Response(200, text=_TIMELINE_ACTIVE))
        timeline = xml.etree.ElementTree.fromstring(_TIMELINE_ACTIVE).find('./Timeline[@type="music"]')
        assert timeline is not None
        assert _CLIENT.get_volume() == int(timeline.get('volume', ''))


@respx.mock
def test_set_volume():
    route = respx.get(re.compile(r'.*/player/playback/setParameters.*')).mock(return_value=Response(200))
    _CLIENT.set_volume(26)
    params = route.calls.last.request.url.params
    assert (params['volume'], params['type']) == ('26', 'music')


@respx.mock
def test_play_playlist_plays_the_queue_from_the_server_with_repeat():
    """PlexAmp plays the queue's first track in the queue, from the server's address, with the server's token."""
    play = respx.get(re.compile(r'.*/player/playback/playMedia.*')).mock(return_value=Response(200))
    repeat = respx.get(re.compile(r'.*/player/playback/setParameters.*')).mock(return_value=Response(200))
    server = PlexServer(name='S', uri='https://203-0-113-1.abc.plex.direct:32405', access_token='server-token', machine_id='m1')

    _CLIENT.play_playlist(server, PlayQueue(id=5131, first_key='/library/metadata/167572'))

    params = play.calls.last.request.url.params
    assert params['key'] == '/library/metadata/167572'
    assert params['containerKey'] == '/playQueues/5131?own=1&window=200'
    assert (params['machineIdentifier'], params['token']) == ('m1', 'server-token')
    assert (params['protocol'], params['address'], params['port']) == ('https', '203-0-113-1.abc.plex.direct', '32405')
    assert repeat.calls.last.request.url.params['repeat'] == '2'


@respx.mock
def test_pause_without_a_machine_id():
    route = respx.get(re.compile(r'.*/player/playback/pause.*')).mock(return_value=Response(200))
    _CLIENT.pause()
    assert 'machineIdentifier' not in route.calls.last.request.url.params
