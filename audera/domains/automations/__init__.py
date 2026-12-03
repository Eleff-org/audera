"""Automation domain layer

Holds the rules for automations: the timeline and the save rule (`timeline`), the color of a new
automation, the automation that plays and its players, and turning every automation off when
PlexAmp turns off. `run` holds the steps that start and end a run.
"""

from audera.dal import automations as automations_dal
from audera.domains.automations.timeline import clock, next_start, overlaps, until, validate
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

    A player is in use while the automation plays on it, or while Audera keeps it muted on PlexAmp
    (also a player that was muted before the start), until the player leaves the run.
    """
    in_use = {}
    for a in automations:
        if a.run is None:
            continue
        for player_id in [*a.run.previous_streams, *a.run.muted_ids, *a.run.silent_ids]:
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
    raise ValueError(f'{other.name} plays until {until(other)}. Start {a.name} after {other.name} ends.')


def save(a: Automation) -> None:
    """Saves `a`, which the user changed, after the save rule. A run that plays keeps playing.

    Raises
    ------
    `ValueError`
        With the notice for the user, from `validate`.
    """
    all_ = automations_dal.get_all()
    validate(a, all_)
    stored = next((other for other in all_ if other.id == a.id), None)
    automations_dal.save(a.model_copy(update={'run': stored.run if stored else None}))


def delete(id: str) -> None:
    """Deletes the automation with `id`.

    Raises
    ------
    `ValueError`
        With the notice for the user, when the automation plays: Audera must end the run first.
    """
    for a in automations_dal.get_all():
        if a.id == id and a.run is not None:
            raise ValueError(f'{a.name} is playing. Turn off {a.name}, then delete it.')
    automations_dal.delete(id)


def turn_off_all() -> None:
    """Turns off every automation. Audera calls this when PlexAmp turns off."""
    automations_dal.save_all([a.model_copy(update={'enabled': False}) for a in automations_dal.get_all()])


__all__ = [
    'any_enabled',
    'check_start',
    'delete',
    'clock',
    'next_color',
    'next_start',
    'overlaps',
    'until',
    'players_in_use',
    'playing',
    'save',
    'turn_off_all',
    'validate',
]
