"""Automation model: a PlexAmp playlist that Audera plays on chosen players"""

from __future__ import annotations

import datetime
from typing import Literal

from pydantic import BaseModel, Field

from audera.models.plex import Playlist

Day = Literal['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
DAYS: tuple[Day, ...] = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')

Color = Literal['blue', 'orange', 'red', 'purple', 'teal', 'pink']
COLORS: tuple[Color, ...] = ('blue', 'orange', 'red', 'purple', 'teal', 'pink')

Starter = Literal['schedule', 'manual']
Fade = Literal[0, 5, 10, 15]
RunState = Literal['starting', 'playing']


class Run(BaseModel):
    """A `class` that represents an automation that plays now.

    Audera saves the run before each change to the players, so that after a restart it can finish
    the start or undo the changes at the end.

    Attributes
    ----------
    started_at: `datetime.datetime`
        When the run started, in the Streamer's local time. The fades count from this time.
    state: `RunState`
        `'starting'` until PlexAmp plays the playlist, then `'playing'`.
    previous_streams: `dict[str, str]`
        The stream of each player in the run at the start, by player id.
    muted_ids: `list[str]`
        The other players on PlexAmp that Audera muted at the start.
    silent_ids: `list[str]`
        The other players on PlexAmp that were already muted at the start. Audera keeps them muted and never unmutes them.
    unmuted_ids: `list[str]`
        The chosen players that were muted at the start. Audera unmutes them, and mutes them again at the end.
    released_ids: `list[str]`
        The players that the user changed while the run played. Audera leaves them where the user put them.
    previous_volume: `int | None`
        PlexAmp's volume before the start, or `None` when PlexAmp did not say.
    """

    started_at: datetime.datetime
    state: RunState = 'starting'
    previous_streams: dict[str, str] = Field(default_factory=dict)
    muted_ids: list[str] = Field(default_factory=list)
    silent_ids: list[str] = Field(default_factory=list)
    unmuted_ids: list[str] = Field(default_factory=list)
    released_ids: list[str] = Field(default_factory=list)
    previous_volume: int | None = None


class Automation(BaseModel):
    """A `class` that represents one automation.

    Attributes
    ----------
    id: `str`
        The automation identifier.
    name: `str`
        The name that the user gives, such as "Wake up".
    enabled: `bool`
        Whether the automation is on.
    starter: `Starter`
        `'schedule'` starts on `days` at `start`, in the Streamer's local time. `'manual'` starts
        when the user taps Start.
    days: `list[Day]`
        The days of a Schedule.
    start: `datetime.time | None`
        The start time of a Schedule.
    play_min: `int`
        How long the automation plays, fades included.
    fade_in_min: `Fade`
        How long PlexAmp's volume rises at the start.
    fade_out_min: `Fade`
        How long PlexAmp's volume falls at the end.
    volume: `int`
        PlexAmp's volume in percent. Each player keeps its own volume.
    player_ids: `list[str]`
        The players that play the automation.
    playlist: `audera.models.plex.Playlist`
        The Plex playlist.
    shuffle: `bool`
        Whether PlexAmp plays the playlist in random order.
    color: `Color`
        The automation's color on its card.
    run: `Run | None`
        The run while the automation plays, else `None`.
    """

    id: str
    name: str = Field(min_length=1)
    enabled: bool = True
    starter: Starter
    days: list[Day] = Field(default_factory=list)
    start: datetime.time | None = None
    play_min: int = Field(ge=15, le=240)
    fade_in_min: Fade = 0
    fade_out_min: Fade = 0
    volume: int = Field(ge=0, le=100)
    player_ids: list[str] = Field(min_length=1)
    playlist: Playlist
    shuffle: bool = False
    color: Color
    run: Run | None = None
