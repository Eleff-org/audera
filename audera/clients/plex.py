"""plex.tv and Plex Media Server HTTP API client: the PIN sign-in, the PlexAmp claim token and
the playlists.

Plain `httpx`, like `clients/plexamp.py`: a failed call raises `httpx.HTTPError`.
"""

import uuid
from importlib.metadata import version as _pkg_version
from typing import Optional

import httpx

import audera
from audera.models.plex import Playlist, PlayQueue, PlexServer

CLIENT_ID = str(uuid.uuid4())
HEADERS = {
    'X-Plex-Product': audera.NAME,
    'X-Plex-Version': _pkg_version('audera'),
    'X-Plex-Client-Identifier': CLIENT_ID,
    'X-Plex-Platform': 'Linux',
    'Accept': 'application/json',
}

RESOURCES_URL = 'https://plex.tv/api/v2/resources'
RESOURCES_PARAMS = {'includeHttps': '1', 'includeRelay': '1'}


def create_pin() -> tuple[int, str]:
    """Creates a plex.tv sign-in PIN, and returns its id and its code."""
    resp = httpx.post(
        'https://plex.tv/api/v2/pins',
        params={'strong': 'true'},
        headers=HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return data['id'], data['code']


def auth_url(code: str) -> str:
    """Returns the app.plex.tv page where the user signs in to Plex and approves the PIN `code`."""
    return f'https://app.plex.tv/auth/#!?clientID={CLIENT_ID}&code={code}&context%5Bdevice%5D%5Bproduct%5D={audera.NAME}'


def poll_pin(pin_id: int) -> Optional[str]:
    """Returns the Plex account token after the user signs in, or `None` before."""
    resp = httpx.get(
        f'https://plex.tv/api/v2/pins/{pin_id}',
        headers=HEADERS,
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json().get('authToken') or None


def get_claim_token(auth_token: str) -> str:
    """Returns a one-time token that claims PlexAmp for the Plex account."""
    resp = httpx.get(
        'https://plex.tv/api/claim/token.json',
        headers={**HEADERS, 'X-Plex-Token': auth_token},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()['token']


class PlexClient:
    """A synchronous client for the Plex account's media server.

    Parameters
    ----------
    token: `str`
        The Plex account token from the PIN sign-in.
    """

    def __init__(self, token: str):
        self.token = token

    def server(self) -> PlexServer:
        """Returns the account's first Plex Media Server, at the first connection that answers.

        A server on the same network as the Streamer answers on a local address, and a server in
        another home answers on its public address, so Audera tries those first and a relay last.

        Raises
        ------
        `LookupError`
            When the account has no server, or no connection answers.
        """
        resp = httpx.get(RESOURCES_URL, params=RESOURCES_PARAMS, headers={**HEADERS, 'X-Plex-Token': self.token}, timeout=10)
        resp.raise_for_status()
        for resource in resp.json():
            if 'server' not in resource.get('provides', '').split(','):
                continue
            same_network = resource.get('publicAddressMatches', False)

            def _order(conn: dict) -> tuple[bool, bool]:
                near = conn['local'] if same_network else conn['address'] == resource.get('publicAddress')
                return conn['relay'], not near

            for conn in sorted(resource.get('connections', []), key=_order):
                try:
                    httpx.get(f'{conn["uri"]}/identity', headers=HEADERS, timeout=3).raise_for_status()
                except httpx.HTTPError:
                    continue
                return PlexServer(
                    name=resource['name'],
                    uri=conn['uri'],
                    access_token=resource['accessToken'],
                    machine_id=resource['clientIdentifier'],
                )
        raise LookupError('Audera could not reach a Plex Media Server for this Plex account.')

    def playlists(self, server: PlexServer) -> list[Playlist]:
        """Returns the server's audio playlists, in the server's order."""
        resp = httpx.get(
            f'{server.uri}/playlists',
            params={'playlistType': 'audio'},
            headers={**HEADERS, 'X-Plex-Token': server.access_token},
            timeout=10,
        )
        resp.raise_for_status()
        return [
            Playlist(
                key=item['ratingKey'], title=item['title'], tracks=item.get('leafCount', 0), duration_ms=item.get('duration', 0)
            )
            for item in resp.json()['MediaContainer'].get('Metadata', [])
        ]

    def create_play_queue(self, server: PlexServer, playlist: Playlist, shuffle: bool = False) -> PlayQueue:
        """Creates a play queue from `playlist` on the server, in random order when `shuffle`, and returns it.

        PlexAmp plays nothing from a playlist key, so Audera gives PlexAmp a play queue.
        """
        resp = httpx.post(
            f'{server.uri}/playQueues',
            params={'type': 'audio', 'playlistID': playlist.key, 'shuffle': '1' if shuffle else '0', 'repeat': '0'},
            headers={**HEADERS, 'X-Plex-Token': server.access_token},
            timeout=10,
        )
        resp.raise_for_status()
        container = resp.json()['MediaContainer']
        return PlayQueue(id=container['playQueueID'], first_key=container['Metadata'][0]['key'])
