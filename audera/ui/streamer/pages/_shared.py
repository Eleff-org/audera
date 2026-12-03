"""Helpers that more than one tab or page of the streamer app uses."""

import asyncio
from typing import TYPE_CHECKING, Literal

from nicegui import ui

from audera.dal import automations as automations_dal
from audera.dal import sources as sources_dal
from audera.dal import volume as volume_dal
from audera.domains import household
from audera.domains.sources import CATALOG
from audera.errors import CommandError
from audera.models.automation import Automation
from audera.models.player import Player
from audera.models.settings import Settings
from audera.ui import components
from audera.ui.streamer.pages._clients import _snapserver

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page

Tab = Literal['Players', 'Sources', 'Automations', 'Settings']

# The toolbar's items, in order, with their Material Symbols (the `sym_o_` prefix in NiceGUI).
TAB_ICONS: dict[Tab, str] = {
    'Players': 'sym_o_hard_disk',
    'Sources': 'sym_o_splitscreen_add',
    'Automations': 'sym_o_automation',
    'Settings': 'sym_o_settings',
}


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


async def unlock(page: 'Page', title: str, body: str = 'Enter the household passcode.', action: str = 'Unlock') -> bool:
    """Unlocks `page` after the household passcode, and returns `True` when the page is unlocked.

    Asks nothing when the page is already unlocked, or when no passcode is set. The page holds its
    refreshes while the dialog is open. See `audera.domains.household` for the rule.
    """
    if page._unlocked or not await asyncio.to_thread(household.has_passcode):
        page._unlocked = True
        return True
    page._dialog_open = True
    try:
        page._unlocked = await components.passcode.ask(title, body, action)
    finally:
        close_dialog(page)
    return page._unlocked


def tab_name(name: Tab) -> str:
    """Returns the HTML for a tab that copy names: the tab's icon, then its name, which do not break apart."""
    icon = TAB_ICONS[name].removeprefix('sym_o_')
    icon_html = f'<i class="q-icon material-symbols-outlined" aria-hidden="true">{icon}</i>'
    return f'<span class="audera-tab-name">{icon_html}{name}</span>'


def toolbar(active: Tab, panels: ui.tab_panels | None = None) -> None:
    """Renders the toolbar at the bottom of the page: one icon for each tab, with its name as the tooltip.

    On `/`, `panels` is the page's tab panels, and Players, Sources and Settings change the panel in place,
    so that the page keeps its unlock. From another page, they open `/?tab=…`. Automations always opens
    `/automations`, which asks for the household passcode on each visit.
    """
    buttons: dict[Tab, ui.button] = {}

    def _on_click(name: Tab) -> None:
        if panels is None or name == 'Automations':
            ui.navigate.to('/automations' if name == 'Automations' else f'/?tab={name}')
            return
        panels.set_value(name)
        for other, button in buttons.items():
            button.classes(add='audera-active' if other == name else '', remove='' if other == name else 'audera-active')

    ui.query('.nicegui-content').classes('audera-with-toolbar')
    with ui.footer().classes('audera-toolbar'):
        for name, icon in TAB_ICONS.items():
            button = ui.button(icon=icon, on_click=lambda n=name: _on_click(n)).props(f'flat no-caps aria-label={name}')
            with button:
                ui.tooltip(name)
            if name == active:
                button.classes('audera-active')
            buttons[name] = button.mark(f'toolbar-{name.lower()}')


def all_automations() -> list[Automation]:
    """Returns every automation, or `[]` when Audera cannot read them, so the tab still renders."""
    try:
        return automations_dal.get_all()
    except CommandError:
        return []


def connected(clients: list[Player]) -> list[Player]:
    """Returns the players in `clients` that are connected to Snapserver, in order."""
    return [c for c in clients if c.connected]


def enabled_ids() -> list[str]:
    """Returns the enabled source ids that name a catalog entry, in catalog order.

    Intersected with `CATALOG` at the point of use because `dal.sources` stores whatever was
    toggled and does not filter: an id left behind by a removed catalog entry renders no card and
    must not count toward the "at least one enabled" guard.
    """
    stored = set(sources_dal.get_enabled())
    return [source.id for source in CATALOG if source.id in stored]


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
