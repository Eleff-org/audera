"""Tests for the Plex client, against responses captured from plex.tv and a shared server."""

import json
import re
from pathlib import Path

import httpx
import pytest
import respx
from httpx import Response

from audera.clients.plex import RESOURCES_URL, PlexClient
from audera.models.plex import Playlist, PlexServer

_FIXTURES = Path(__file__).parent.parent / 'fixtures' / 'plex'
_RESOURCES = json.loads((_FIXTURES / 'resources.json').read_text())
_PLAYLISTS = json.loads((_FIXTURES / 'playlists.json').read_text())
_PLAYQUEUE = json.loads((_FIXTURES / 'playqueue.json').read_text())
_SERVER = next(r for r in _RESOURCES if r['provides'] == 'server')


@respx.mock
def test_server_uses_the_public_address_of_a_server_in_another_home():
    """The fixture's server is shared from another home (`publicAddressMatches` is false), so its
    local addresses are not on the Streamer's network. A relay would answer too, but last."""
    public = next(c['uri'] for c in _SERVER['connections'] if c['address'] == _SERVER['publicAddress'])
    respx.get(RESOURCES_URL).mock(return_value=Response(200, json=_RESOURCES))
    identity = respx.get(re.compile(r'.*/identity')).mock(return_value=Response(200))

    server = PlexClient('account-token').server()

    assert server == PlexServer(
        name=_SERVER['name'], uri=public, access_token=_SERVER['accessToken'], machine_id=_SERVER['clientIdentifier']
    )
    assert identity.calls[0].request.url == f'{public}/identity'


@respx.mock
def test_server_tries_the_next_connection_when_one_does_not_answer():
    respx.get(RESOURCES_URL).mock(return_value=Response(200, json=_RESOURCES))
    calls: list[str] = []

    def _identity(request: httpx.Request) -> Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            raise httpx.ConnectTimeout('no route', request=request)
        return Response(200)

    respx.get(re.compile(r'.*/identity')).mock(side_effect=_identity)
    server = PlexClient('account-token').server()
    assert server.uri == calls[1].removesuffix('/identity')


@respx.mock
def test_server_raises_when_no_connection_answers():
    respx.get(RESOURCES_URL).mock(return_value=Response(200, json=_RESOURCES))
    respx.get(re.compile(r'.*/identity')).mock(side_effect=httpx.ConnectError('down'))
    with pytest.raises(LookupError):
        PlexClient('account-token').server()


@respx.mock
def test_playlists_use_the_server_token():
    """A shared server rejects the account token, so the request carries the server's own token."""
    server = PlexServer(name='Svartalfheim', uri='https://plex.example:32400', access_token='server-token')
    route = respx.get('https://plex.example:32400/playlists').mock(return_value=Response(200, json=_PLAYLISTS))

    playlists = PlexClient('account-token').playlists(server)

    assert route.calls[0].request.headers['X-Plex-Token'] == 'server-token'
    assert route.calls[0].request.url.params['playlistType'] == 'audio'
    items = _PLAYLISTS['MediaContainer']['Metadata']
    assert [p.title for p in playlists] == [item['title'] for item in items]
    assert playlists[0].key == items[0]['ratingKey']
    assert playlists[0].tracks == items[0]['leafCount']
    assert playlists[0].duration_ms == items[0]['duration']


@respx.mock
@pytest.mark.parametrize(('shuffle', 'param'), [(False, '0'), (True, '1')])
def test_create_play_queue_from_a_playlist(shuffle, param):
    """The queue's id and first track come from the server's answer, and the request carries the server's token."""
    server = PlexServer(name='Svartalfheim', uri='https://plex.example:32400', access_token='server-token')
    route = respx.post('https://plex.example:32400/playQueues').mock(return_value=Response(200, json=_PLAYQUEUE))
    playlist = Playlist(key=str(_PLAYQUEUE['MediaContainer']['playQueuePlaylistID']), title='Tracks')

    queue = PlexClient('account-token').create_play_queue(server, playlist, shuffle)

    request = route.calls[0].request
    assert request.headers['X-Plex-Token'] == 'server-token'
    assert (request.url.params['type'], request.url.params['playlistID']) == ('audio', playlist.key)
    assert request.url.params['shuffle'] == param
    assert queue.id == _PLAYQUEUE['MediaContainer']['playQueueID']
    assert queue.first_key == _PLAYQUEUE['MediaContainer']['Metadata'][0]['key']
