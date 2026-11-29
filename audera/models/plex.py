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
    """

    name: str
    uri: str
    access_token: str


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
