"""Automation domain layer

Holds the rules for automations: the timeline and the save rule (`timeline`), the color of a new
automation, and turning every automation off when PlexAmp turns off.
"""

from audera.dal import automations as automations_dal
from audera.domains.automations.timeline import next_start, overlaps, validate
from audera.models.automation import COLORS, Automation, Color


def next_color(automations: list[Automation]) -> Color:
    """Returns the first color that no automation uses, or the next color in turn when all are used."""
    used = {a.color for a in automations}
    return next((color for color in COLORS if color not in used), COLORS[len(automations) % len(COLORS)])


def any_enabled(automations: list[Automation]) -> bool:
    """Returns `True` when at least one automation is on."""
    return any(a.enabled for a in automations)


def turn_off_all() -> None:
    """Turns off every automation. Audera calls this when PlexAmp turns off."""
    automations_dal.save_all([a.model_copy(update={'enabled': False}) for a in automations_dal.get_all()])


__all__ = ['any_enabled', 'next_color', 'next_start', 'overlaps', 'turn_off_all', 'validate']
