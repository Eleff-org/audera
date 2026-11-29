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
    color: `Color`
        The automation's color on its card.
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
    color: Color
