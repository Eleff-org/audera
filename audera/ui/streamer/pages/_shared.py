"""Helpers that more than one tab or page of the streamer app uses."""

import datetime
from typing import TYPE_CHECKING

from nicegui import ui

from audera.dal import sources as sources_dal
from audera.dal import volume as volume_dal
from audera.domains.sources import CATALOG
from audera.models.settings import Settings
from audera.ui.streamer.pages._clients import _snapserver

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page


def close_dialog(page: 'Page') -> None:
    """Clears ``_dialog_open`` and replays deferred tab refreshes if any were queued."""
    page._dialog_open = False
    tabs = page._deferred_tabs
    if not tabs:
        return
    page._deferred_tabs = set()
    if 'sources' in tabs:
        page._build_sources_tab.refresh()
    if 'settings' in tabs:
        page._build_settings_tab.refresh()
    if 'players' in tabs:
        page._build_players_tab.refresh()
    if 'automations' in tabs:
        page._build_automations_page.refresh()


def enabled_ids() -> list[str]:
    """Returns the enabled source ids that name a catalog entry, in catalog order.

    Intersected with `CATALOG` at the point of use because `dal.sources` stores whatever was
    toggled and does not filter: an id left behind by a removed catalog entry renders no card and
    must not count toward the "at least one enabled" guard.
    """
    stored = set(sources_dal.get_enabled())
    return [source.id for source in CATALOG if source.id in stored]


def attachable(source_id: str, status: dict[str, str]) -> bool:
    """Returns whether a player's group may be pointed at `source_id`.

    A source is attachable when Snapserver names it and its status word is not `'disabled'`.
    `'playing'` and `'idle'` are both attachable. Absence and Snapserver's own `'disabled'` both
    mean its backend is not feeding the stream, and an assignment made there produces silence with
    no error.

    Fails open: a word this build does not know stays attachable, since refusing a live source
    reads as a broken control.

    Parameters
    ----------
    source_id: `str`
        The source id being offered as a destination.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    return status.get(source_id, '') not in ('', 'disabled')


def label(source_id: str) -> str:
    """Returns a source id's display label, falling back to the id itself.

    Parameters
    ----------
    source_id: `str`
        The source id.
    """
    for source in CATALOG:
        if source.id == source_id:
            return source.label
    return source_id


def status_dot(text: str, hue: str) -> ui.element:
    """Returns a status dot in `hue`, with `text` as its tooltip and its `aria-label`.

    Parameters
    ----------
    text: `str`
        The status word, from `stream_state`.
    hue: `str`
        The Tailwind hue, from `stream_state`.
    """
    dot = ui.element('span').classes(f'inline-block w-2 h-2 rounded-full bg-{hue}-500')
    dot.props(f'role=img aria-label="{text}"').tooltip(text)
    return dot


def notify_failure(message: str, exc: Exception) -> None:
    """Notifies a failed host mutation, preferring a service's own reason.

    `getattr` rather than `exc.stderr` because `@platform.requires('dietpi')` raises
    `RuntimeError`, which has no `stderr`.

    Parameters
    ----------
    message: `str`
        What was being attempted.
    exc: `Exception`
        The exception raised.
    """
    detail = (getattr(exc, 'stderr', '') or str(exc)).strip()
    ui.notify(f'{message}: {detail}', type='negative', position='top-right')


def stream_state(stream_id: str, status: dict[str, str]) -> tuple[str, str]:
    """Returns a stream's status `(text, hue)`, or `('', '')` for the unassigned section.

    Snapserver's own vocabulary: `'playing'`, `'idle'`, or `'disabled'`, the last meaning its
    backend process is not feeding the stream, plus `'not running'` when Snapserver has no such
    stream. The hue is a Tailwind color name, rendered at 500.

    Parameters
    ----------
    stream_id: `str`
        The section's stream id, or `''` for the unassigned section.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    if not stream_id:
        # Nothing is running at unassigned, so there is no status word to report.
        return '', ''
    if stream_id in status:
        state = status[stream_id]
        return state, 'green' if state == 'playing' else 'gray'
    return 'not running', 'red'


def apply_volume(settings: Settings, camilla, client_id: str, percent: int) -> None:
    """Writes one player's volume through the triad: CamillaDSP (the real loudness), the volume
    DAL, and the Snapcast 0/100 mute sidecar. The slider and Save/Restore share this path so the
    three writes never drift.
    """
    camilla.set_percent_volume(percent)
    volume_dal.set(client_id, percent)
    muted = percent <= 0
    _snapserver(settings).set_client_volume(client_id, 0 if muted else 100, muted=muted)


def clock(t: datetime.time | datetime.datetime) -> str:
    """Returns `t` as a 12-hour time with AM or PM, such as "6:45 AM"."""
    return f'{t.hour % 12 or 12}:{t.minute:02d} {"AM" if t.hour < 12 else "PM"}'
