"""Plex-Amp local HTTP API client"""

import urllib.parse
import xml.etree.ElementTree
from typing import Optional

import httpx

import audera
from audera.models import stream
from audera.models.plex import PlayQueue, PlexServer


class PlexAmpClient:
    """A synchronous client for the Plex-Amp local HTTP API.

    Parameters
    ----------
    host: `str`
        The hostname or IP address of the Plex-Amp instance.
    port: `int`
        The HTTP port of Plex-Amp (default 32500).
    """

    def __init__(self, host: str, port: int = audera.PLEXAMP_PORT):
        self.host = host
        self.port = port
        self._base = 'http://%s:%d' % (host, port)

    def get_now_playing(self) -> Optional[stream.Stream]:
        """Returns the currently playing stream via the timeline poll endpoint,
        or `None` if nothing is playing.
        """
        response = httpx.get(
            '%s/player/timeline/poll' % self._base,
            params={'wait': '0', 'commandID': '1', 'includeMetadata': '1'},
            timeout=5,
        )
        response.raise_for_status()
        root = xml.etree.ElementTree.fromstring(response.text)
        tl = root.find('./Timeline[@type="music"]')
        if tl is None or tl.get('state') == 'stopped':
            return None
        # When includeMetadata=1, track attributes are on the first child element
        meta = tl[0] if len(tl) else tl
        title = meta.get('title', '')
        grandparent = meta.get('grandparentTitle', '')
        track_title = '%s — %s' % (grandparent, title) if grandparent else title
        return stream.Stream(
            id=meta.get('ratingKey', ''),
            name=meta.get('parentTitle', track_title),
            uri='',
            status='playing' if tl.get('state') == 'playing' else 'paused',
            current_track=track_title or None,
        )

    def _timeline(self) -> xml.etree.ElementTree.Element | None:
        """Returns PlexAmp's music timeline, or `None` when PlexAmp sends none."""
        response = httpx.get(
            '%s/player/timeline/poll' % self._base,
            params={'wait': '0', 'commandID': '1'},
            timeout=5,
        )
        response.raise_for_status()
        return xml.etree.ElementTree.fromstring(response.text).find('./Timeline[@type="music"]')

    def get_volume(self) -> int | None:
        """Returns PlexAmp's volume in percent, or `None` when the timeline has no volume."""
        tl = self._timeline()
        volume = tl.get('volume') if tl is not None else None
        return int(volume) if volume else None

    def _set_parameters(self, **params: str | int) -> None:
        httpx.get(
            '%s/player/playback/setParameters' % self._base,
            params={**params, 'type': 'music', 'commandID': '1'},
            timeout=5,
        ).raise_for_status()

    def set_volume(self, percent: int) -> None:
        """Sets PlexAmp's volume.

        Parameters
        ----------
        percent: `int`
            The volume, 0 to 100.
        """
        self._set_parameters(volume=percent)

    def play_playlist(self, server: PlexServer, queue: PlayQueue) -> None:
        """Plays the play queue `queue` from `server`, with repeat on.

        Parameters
        ----------
        server: `audera.models.plex.PlexServer`
            The Plex Media Server that holds the queue. PlexAmp uses the server's own token.
        queue: `audera.models.plex.PlayQueue`
            The play queue, from `PlexClient.create_play_queue`.
        """
        uri = urllib.parse.urlsplit(server.uri)
        httpx.get(
            '%s/player/playback/playMedia' % self._base,
            params={
                'key': queue.first_key,
                'offset': '0',
                'containerKey': f'/playQueues/{queue.id}?own=1&window=200',
                'machineIdentifier': server.machine_id,
                'protocol': uri.scheme,
                'address': uri.hostname or '',
                'port': str(uri.port or (443 if uri.scheme == 'https' else 32400)),
                'token': server.access_token,
                'type': 'music',
                'commandID': '1',
            },
            timeout=10,
        ).raise_for_status()
        self._set_parameters(repeat=2)

    def play(self, machine_id: str):
        """Resumes playback on the given Plex player.

        Parameters
        ----------
        machine_id: `str`
            The Plex machine identifier for the player.
        """
        httpx.get(
            '%s/player/playback/play' % self._base,
            params={'commandID': '1', 'machineIdentifier': machine_id},
        ).raise_for_status()

    def pause(self, machine_id: str = ''):
        """Pauses playback on the given Plex player.

        Parameters
        ----------
        machine_id: `str`
            The Plex machine identifier for the player. PlexAmp pauses its own playback without it.
        """
        params = {'commandID': '1', 'type': 'music'}
        if machine_id:
            params['machineIdentifier'] = machine_id
        httpx.get('%s/player/playback/pause' % self._base, params=params, timeout=5).raise_for_status()

    def skip(self, machine_id: str):
        """Skips to the next track on the given Plex player.

        Parameters
        ----------
        machine_id: `str`
            The Plex machine identifier for the player.
        """
        httpx.get(
            '%s/player/playback/skipNext' % self._base,
            params={'commandID': '1', 'machineIdentifier': machine_id},
        ).raise_for_status()
