"""Audera app index"""

from typing import TYPE_CHECKING

from nicegui import ui

import audera
from audera.domains import household
from audera.ui import components
from audera.ui.streamer.pages.settings import open_passcode_dialog

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page

# `ui.tabs.on_value_change` reports the tab name rather than the `ui.tab` element, so the handler
# and the constructor must agree on the string.
_PLAYERS_TAB = 'Players'
_SOURCES_TAB = 'Sources'
_SETTINGS_TAB = 'Settings'


async def render(page: 'Page', tab: str = _PLAYERS_TAB, passcode: str = '') -> None:
    """Renders the main dashboard page, on `tab` (a tab name, such as "Settings").

    `passcode='set'` also opens the household passcode dialog, for the Automations page's "Set passcode".

    The Players tab reads from the broker cache, so no async I/O is needed for the initial build.
    The broker's dirty callback drives subsequent rebuilds.
    """
    components.header.render(audera.NAME.capitalize())

    with ui.tabs().classes('w-full') as tabs:
        players_tab = ui.tab(_PLAYERS_TAB)
        sources_tab = ui.tab(_SOURCES_TAB)
        settings_tab = ui.tab(_SETTINGS_TAB)

    with ui.tab_panels(tabs, value=tab if tab in (_SOURCES_TAB, _SETTINGS_TAB) else _PLAYERS_TAB).classes('w-full'):
        with ui.tab_panel(players_tab):
            page._build_players_tab()  # type: ignore
        with ui.tab_panel(sources_tab):
            page._build_sources_tab()  # type: ignore
        with ui.tab_panel(settings_tab):
            page._build_settings_tab()  # type: ignore

    entered_sources = False

    def _on_tab_change(e) -> None:
        nonlocal entered_sources
        if e.value != _SOURCES_TAB:
            return
        if not entered_sources:
            entered_sources = True
            return
        if page._claim_in_flight:
            return
        page._build_sources_tab.refresh()

    tabs.on_value_change(_on_tab_change)
    if passcode == 'set':
        open_passcode_dialog(page, household.has_passcode())
