"""When an automation plays: the weekly timeline, the overlap rule, the save rule and the fades.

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


def clock(t: datetime.time | datetime.datetime) -> str:
    """Returns `t` as a 12-hour time with AM or PM, such as "6:45 AM"."""
    return f'{t.hour % 12 or 12}:{t.minute:02d} {"AM" if t.hour < 12 else "PM"}'


def due(a: Automation, now: datetime.datetime) -> datetime.datetime | None:
    """Returns the start of the Schedule run that plays at `now`, or `None` when no run plays.

    A run that starts before midnight plays on into the next day.
    """
    if not a.enabled or a.starter != 'schedule' or a.start is None:
        return None
    for days_back in (0, 1):  # "Play for" is at most 240 min, so a run started today or yesterday
        day = now.date() - datetime.timedelta(days=days_back)
        at = datetime.datetime.combine(day, a.start)
        if DAYS[day.weekday()] in a.days and at <= now < ends_at(a, at):
            return at
    return None


def ends_at(a: Automation, started_at: datetime.datetime) -> datetime.datetime:
    """Returns when a run of `a` that started at `started_at` ends."""
    return started_at + datetime.timedelta(minutes=a.play_min)


def until(a: Automation) -> str:
    """Returns when the run of `a` ends, as a 12-hour time such as "7:30 AM"."""
    assert a.run is not None
    return clock(ends_at(a, a.run.started_at))


def gain(a: Automation, started_at: datetime.datetime, now: datetime.datetime) -> float:
    """Returns the part of the automation's volume that PlexAmp plays at `now`, from 0 to 1.

    The volume rises from 0 over the fade in, and falls to 0 over the fade out, both inside "Play for".
    """
    played = (now - started_at).total_seconds() / 60
    left = a.play_min - played
    level = 1.0
    if a.fade_in_min:
        level = min(level, played / a.fade_in_min)
    if a.fade_out_min:
        level = min(level, left / a.fade_out_min)
    return max(0.0, min(1.0, level))
