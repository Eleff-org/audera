"""When a Schedule plays: the weekly timeline, the overlap rule and the save rule.

Pure functions of the automations and the time. A Schedule's times are the Streamer's local time.
"""

import datetime

from audera.models.automation import DAYS, Automation, Day

_WEEK_MIN = 7 * 24 * 60


def _starts(a: Automation) -> list[tuple[Day, int]]:
    """Returns each day of a Schedule with its start, in minutes from Monday 0:00."""
    if a.starter != 'schedule' or a.start is None:
        return []
    minute = a.start.hour * 60 + a.start.minute
    return [(day, DAYS.index(day) * 24 * 60 + minute) for day in a.days]


def overlaps(a: Automation, b: Automation) -> list[Day]:
    """Returns the days on which `a` starts and plays at the same time as `b`, in week order.

    A run that starts on Sunday night and plays past midnight overlaps a Monday morning run.
    """
    days = []
    for day, start_a in _starts(a):
        for _, start_b in _starts(b):
            if (start_b - start_a) % _WEEK_MIN < a.play_min or (start_a - start_b) % _WEEK_MIN < b.play_min:
                days.append(day)
                break
    return days


def validate(a: Automation, others: list[Automation]) -> None:
    """Checks that the user can save `a` next to `others`, the other automations.

    Raises
    ------
    `ValueError`
        With the notice for the user: when a Schedule has no day or no start, when the fades are
        longer than "Play for", or when `a` is on and overlaps another Schedule that is on.
    """
    if a.starter == 'schedule' and (not a.days or a.start is None):
        raise ValueError('Choose the days and the start.')
    if a.fade_in_min + a.fade_out_min > a.play_min:
        raise ValueError('The fade in and the fade out are longer than "Play for". Make the fades shorter.')
    if not a.enabled:
        return
    for other in others:
        if other.id == a.id or not other.enabled:
            continue
        days = overlaps(a, other)
        if days:
            names = ', '.join(day.capitalize() for day in days)
            raise ValueError(f'{a.name} overlaps {other.name} on {names}. Change the start or the days.')


def next_start(automations: list[Automation], now: datetime.datetime) -> tuple[Automation, datetime.datetime] | None:
    """Returns the Schedule that starts next after `now`, with its start, or `None` when no Schedule is on."""
    found: tuple[Automation, datetime.datetime] | None = None
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for a in automations:
        if not a.enabled or a.start is None:
            continue
        for _, start in _starts(a):
            days_ahead = (start // (24 * 60) - now.weekday()) % 7
            at = midnight + datetime.timedelta(days=days_ahead, minutes=start % (24 * 60))
            if at <= now:
                at += datetime.timedelta(days=7)
            if found is None or at < found[1]:
                found = (a, at)
    return found
