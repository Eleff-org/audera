"""Plex Media Server and playlist models"""

from __future__ import annotations

from pydantic import BaseModel


class PlexServer(BaseModel):
    """A Plex Media Server that the Plex account can reach.

    Attributes
    ----------
    name: `str`
        The server's name, such as "Svartalfheim".
    uri: `str`
        The base URL of the connection that answered.
    access_token: `str`
        The server's own token. A shared server rejects the account token.
    machine_id: `str`
        The server's Plex machine identifier, which PlexAmp needs to play from the server.
    """

    name: str
    uri: str
    access_token: str
    machine_id: str = ''


class Playlist(BaseModel):
    """A Plex audio playlist.

    Attributes
    ----------
    key: `str`
        The playlist's Plex `ratingKey`.
    title: `str`
        The playlist's title.
    tracks: `int`
        The number of tracks.
    duration_ms: `int`
        The total length in milliseconds.
    """

    key: str
    title: str
    tracks: int = 0
    duration_ms: int = 0


class PlayQueue(BaseModel):
    """A Plex play queue, which PlexAmp plays from.

    Attributes
    ----------
    id: `int`
        The play queue's id.
    first_key: `str`
        The key of the queue's first track, such as "/library/metadata/200896".
    """

    id: int
    first_key: str
