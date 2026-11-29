"""Automation domain layer

Holds the rules for automations: the timeline and the save rule (`timeline`), the color of a new
automation, the automation that plays and its players, and turning every automation off when
PlexAmp turns off. `run` holds the steps that start and end a run.
"""

from audera.dal import automations as automations_dal
from audera.domains.automations.timeline import clock, ends_at, next_start, overlaps, validate
from audera.models.automation import COLORS, Automation, Color


def next_color(automations: list[Automation]) -> Color:
    """Returns the first color that no automation uses, or the next color in turn when all are used."""
    used = {a.color for a in automations}
    return next((color for color in COLORS if color not in used), COLORS[len(automations) % len(COLORS)])


def any_enabled(automations: list[Automation]) -> bool:
    """Returns `True` when at least one automation is on."""
    return any(a.enabled for a in automations)


def playing(automations: list[Automation]) -> Automation | None:
    """Returns the automation that plays now, or `None`. Only one automation plays at a time."""
    return next((a for a in automations if a.run is not None), None)


def players_in_use(automations: list[Automation]) -> dict[str, Automation]:
    """Returns the automation that uses each player, by player id.

    A player is in use while the automation plays on it, or while Audera keeps it muted on PlexAmp,
    until the player leaves the run.
    """
    in_use = {}
    for a in automations:
        if a.run is None:
            continue
        for player_id in [*a.run.previous_streams, *a.run.muted_ids]:
            if player_id not in a.run.released_ids:
                in_use[player_id] = a
    return in_use


def check_start(automations: list[Automation], a: Automation) -> None:
    """Checks that the user can start `a` now.

    Raises
    ------
    `ValueError`
        With the notice for the user, when another automation plays. There is one PlexAmp.
    """
    other = playing(automations)
    if other is None or other.run is None:
        return
    until = clock(ends_at(other, other.run.started_at))
    raise ValueError(f'{other.name} plays until {until}. Start {a.name} after {other.name} ends.')


def turn_off_all() -> None:
    """Turns off every automation. Audera calls this when PlexAmp turns off."""
    automations_dal.save_all([a.model_copy(update={'enabled': False}) for a in automations_dal.get_all()])


__all__ = [
    'any_enabled',
    'check_start',
    'clock',
    'next_color',
    'next_start',
    'overlaps',
    'players_in_use',
    'playing',
    'turn_off_all',
    'validate',
]
