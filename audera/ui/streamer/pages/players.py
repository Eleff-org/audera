"""The Players tab of the streamer app: each player card, its stream, its volume and its settings."""

from typing import TYPE_CHECKING, Callable, NamedTuple

from nicegui import ui
from nicegui.elements.mixins.disableable_element import DisableableElement

from audera.clients import SnapserverClient
from audera.domains import automations
from audera.domains.automations import run, timeline
from audera.domains.sources import attachable
from audera.errors import CommandError
from audera.models.automation import Automation
from audera.models.player import Player
from audera.ui import features
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages import _plex
from audera.ui.streamer.pages._clients import _camilladsp, _snapserver
from audera.ui.streamer.pages._shared import (
    all_automations,
    apply_volume,
    close_dialog,
    connected,
    enabled_ids,
    label,
    notify_failure,
    status_dot,
    stream_state,
    unlock,
)

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page


_NO_GROUP_MESSAGE = 'This player is not in a Snapcast group yet.'


_NO_DESTINATION_MESSAGE = 'There is nowhere else to move this player.'


# The by-stream layout's section for players whose stream Snapserver did not name. A marker
# suffix has to be non-empty, and no catalog entry can collide with `''`.
_UNASSIGNED_SECTION = 'unassigned'


# What both layouts call a player whose stream Snapserver did not name.
_UNASSIGNED_LABEL = 'Unassigned'


_UNASSIGNED_MESSAGE = 'Snapserver has not said what this player is listening to.'


class _Assignment(NamedTuple):
    """A `class` that represents one player's stream assignment, projected for its card.

    Built once per render by `_assignment`, which is pure, so a card never issues I/O of its own.

    Attributes
    ----------
    stream_id: `str`
        The stream the player's group is listening to, or `''` when Snapserver did not say.
    destinations: `dict[str, str]`
        The move destinations, mapping source id -> display label: the current stream first, then
        the enabled set in catalog order. A `dict` because a move renders the label and sends the
        id to `Group.SetStream`; the two differ (`Spotify` vs. `Spotify Connect`), and sending the
        label mis-routes with no error.
    siblings: `int`
        The other connected players sharing this player's group. Always `0` for anything Audera
        creates; non-zero only where Snapweb merged clients into one group.
    in_use_by: `audera.models.automation.Automation | None`
        The automation that uses this player, from `automations.players_in_use`. While the page is
        locked, every control on the card is disabled but the automation chip.
    playing: `audera.models.automation.Automation | None`
        The automation that plays now, which uses PlexAmp, from `automations.playing`.
    """

    stream_id: str
    destinations: dict[str, str]
    siblings: int
    in_use_by: Automation | None = None
    playing: Automation | None = None


def _group_streams_from_hub() -> dict[str, str]:
    """Returns the stream id each Snapcast group is listening to, from the broker cache."""
    try:
        return {group.id: group.stream_id for group in broker.get().cache.groups}
    except Exception:
        return {}


def _assignment(
    client: Player,
    clients: list[Player],
    streams: dict[str, str],
    enabled: list[str],
    all_automations: list[Automation],
) -> _Assignment:
    """Returns one player's `_Assignment`. Pure; every input is already fetched.

    Parameters
    ----------
    client: `audera.models.player.Player`
        The Snapcast client being rendered.
    clients: `list[audera.models.player.Player]`
        Every Snapcast client, from `get_clients()`.
    streams: `dict[str, str]`
        The stream id per group id, from `_group_streams`.
    enabled: `list[str]`
        The enabled source ids, from `enabled_ids`.
    all_automations: `list[audera.models.automation.Automation]`
        Every automation, from `_shared.all_automations`.
    """
    stream_id = streams.get(client.group_id, '') if client.group_id else ''

    # The current stream leads, so a group parked on a stream outside the enabled set still has its
    # own value among the options. A `ui.select` whose value is absent from its options renders
    # blank, which reads as "unassigned".
    destinations = {stream_id: label(stream_id)} if stream_id else {}
    for id in enabled:
        destinations.setdefault(id, label(id))

    # Connected only, matching the tab's own contents, so the caption does not name a player that
    # appears nowhere on screen.
    siblings = sum(1 for other in connected(clients) if other.id != client.id and other.group_id == client.group_id)
    in_use_by = automations.players_in_use(all_automations).get(client.id)
    return _Assignment(
        stream_id, destinations, siblings if client.group_id else 0, in_use_by, automations.playing(all_automations)
    )


def _stream_caption(siblings: int) -> str:
    """Returns the move menu's caption, naming the players a move would affect.

    The menu is the one place that names the group, and both groupings open it. `siblings` is non-zero only where Snapweb
    merged clients into one group, in which case moving one player moves all of them.

    Parameters
    ----------
    siblings: `int`
        The other connected players sharing this player's group.
    """
    if siblings == 0:
        return 'Stream'
    return f'Stream (shared with {siblings} other player{"" if siblings == 1 else "s"})'


def _stream_tint(source_id: str, status: dict[str, str]) -> str:
    """Returns the assignment chip's colour classes: a text colour and a 10 % tint of the same
    hue.

    `stream_state`'s three rungs in the chip's own idiom, plus a fourth for the unassigned case,
    which only the by-player layout can render. The tint makes liveness readable down a stack of
    cards without a second word on every row.

    Parameters
    ----------
    source_id: `str`
        The stream the player's group is listening to, or `''` when Snapserver did not say.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    # Unassigned is gray, since red would report a fault where there is none.
    hue = stream_state(source_id, status)[1] or 'gray'
    return f'text-{hue}-500 bg-{hue}-500/10'


def _stream_summary(source_id: str, status: dict[str, str]) -> str:
    """Returns the assignment chip's tooltip: the status word its tint stands for.

    The chip spends its one line of text on the stream's label, so the word behind the tint is
    reachable only from a tooltip.

    Parameters
    ----------
    source_id: `str`
        The stream the player's group is listening to, or `''` when Snapserver did not say.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    if not source_id:
        return _UNASSIGNED_MESSAGE
    text, _ = stream_state(source_id, status)
    return f'{label(source_id)} — {text}'


def _move_destinations(assignment: _Assignment) -> dict[str, str]:
    """Returns a move menu's rows: every destination but the one the player is already on.

    The current stream is omitted, since the section header or the chip doing the opening already
    names it.

    Parameters
    ----------
    assignment: `audera.ui.streamer.pages.players._Assignment`
        The client's stream assignment, from `_assignment`.
    """
    return {id: label for id, label in assignment.destinations.items() if id != assignment.stream_id}


def _move_refusal(client: Player, destinations: dict[str, str], status: dict[str, str]) -> str:
    """Returns why a move trigger must be disabled, or `''` when the move may be offered.

    Both triggers refuse on the same two grounds, so the grounds live here and only the rendering
    is per-layout.

    Parameters
    ----------
    client: `audera.models.player.Player`
        The Snapcast client whose group would be moved.
    destinations: `dict[str, str]`
        The menu's rows, from `_move_destinations`.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    if not client.group_id:
        # `set_group_stream('', …)` is an RPC with no target.
        return _NO_GROUP_MESSAGE
    if not any(attachable(id, status) for id in destinations):
        # An attachable destination rather than any destination: a menu of nothing but greyed rows
        # offers no move.
        return _NO_DESTINATION_MESSAGE
    return ''


def _sections(
    connected_clients: list[Player],
    assignments: dict[str, _Assignment],
    enabled: list[str],
) -> dict[str, list[Player]]:
    """Returns the by-stream layout's sections, mapping stream id -> its connected players.

    Seeded from `enabled` so an empty stream keeps its header, then extended per player via
    `setdefault` so a group parked on a stream outside that set gets its own section. Dict
    insertion order is the rendering order: the enabled ids in catalog order, then any other stream
    a group is parked on, then `''`.

    Parameters
    ----------
    connected_clients: `list[audera.models.player.Player]`
        The connected Snapcast clients.
    assignments: `dict[str, audera.ui.streamer.pages.players._Assignment]`
        Each client's stream assignment, keyed by client id.
    enabled: `list[str]`
        The enabled source ids, from `enabled_ids`.
    """
    sections: dict[str, list[Player]] = {id: [] for id in enabled}
    for client in connected_clients:
        sections.setdefault(assignments[client.id].stream_id, []).append(client)
    return sections


def build_players_tab(page: 'Page') -> None:
    """Renders the Players tab from the broker cache. Synchronous — no I/O.

    Called by ``Page._build_players_tab``, the ``@ui.refreshable`` method that owns the refresh
    target (so refreshes are keyed per ``Page`` instance).

    All data comes from ``broker.get().cache``. The broker's dirty callback drives rebuilds when the
    cache changes.
    """
    try:
        state = broker.get().cache
    except Exception:
        ui.label('No Snapcast clients found.').classes('text-gray-500')
        return

    clients = state.clients
    connected_clients = connected(clients)
    if not connected_clients:
        ui.label('No Snapcast clients found.').classes('text-gray-500')
        return

    streams = _group_streams_from_hub()
    status = state.stream_status
    volumes = {c.id: state.volumes.get(c.id) for c in connected_clients}

    FF_GROUPING_BY_STREAM = features.flag_enabled(page.settings, features.PLAYER_GROUPING_KEY, features.FF_GROUPING_BY_STREAM)
    enabled = enabled_ids()
    known = all_automations()
    assignments = {c.id: _assignment(c, clients, streams, enabled, known) for c in connected_clients}

    if not FF_GROUPING_BY_STREAM:
        for client in connected_clients:
            _build_player_card(page, client, assignments[client.id], status, volumes[client.id], by_stream=False)
        return

    for stream_id, members in _sections(connected_clients, assignments, enabled).items():
        _build_stream_section(page, stream_id, members, assignments, status, volumes)


def _build_stream_section(
    page: 'Page',
    stream_id: str,
    members: list[Player],
    assignments: dict[str, _Assignment],
    status: dict[str, str],
    volumes: dict[str, int | None],
) -> None:
    """Renders one stream's header and the cards of the players listening to it.

    Empty streams are shown rather than hidden, since an enabled source with nothing pointed at it
    is still a destination the move menu names.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    stream_id: `str`
        The section's stream id, or `''` for the unassigned section.
    members: `list[audera.models.player.Player]`
        The connected players listening to the stream.
    assignments: `dict[str, audera.ui.streamer.pages.players._Assignment]`
        Each client's stream assignment, keyed by client id.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    volumes: `dict[str, int]`
        Each client's CamillaDSP percent volume, keyed by client id, from `_volumes`. `None`
        where the daemon could not be read.
    """
    section_id = stream_id or _UNASSIGNED_SECTION
    with ui.column().classes('w-full gap-2 mb-4'):
        with ui.row().classes('items-center gap-3 w-full'):
            (
                ui.label(label(stream_id) if stream_id else _UNASSIGNED_LABEL)
                .classes('font-medium')
                .mark(f'stream-header stream-header-{section_id}')
            )
            text, hue = stream_state(stream_id, status)
            if text:
                status_dot(text, hue).mark(f'stream-status-{section_id}')
            in_use = [client for client in members if assignments[client.id].in_use_by is not None]
            if in_use:
                ui.space()
                _build_automation_chip(page, assignments[in_use[0].id].in_use_by).mark(f'stream-automation-{section_id}')

        if not members:
            with ui.card().classes('w-full mb-2'):
                ui.label('No players assigned').classes('text-gray-500').mark(f'stream-empty-{section_id}')
            return

        for client in members:
            _build_player_card(page, client, assignments[client.id], status, volumes[client.id], by_stream=True)


def _build_player_card(
    page: 'Page',
    client: Player,
    assignment: _Assignment,
    status: dict[str, str],
    volume: int | None,
    by_stream: bool,
) -> None:
    """Renders one player's card, identical under both groupings but for its assignment
    affordance.

    `by_stream` is consulted at two points: the header row takes the move button, the card body
    takes the stream chip. Both open the same menu, and everything else is single-copy.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    client: `audera.models.player.Player`
        The Snapcast client being rendered.
    assignment: `audera.ui.streamer.pages.players._Assignment`
        The client's stream assignment, from `_assignment`.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`. Alongside `assignment`
        rather than inside it, because the assignment affordance needs the word itself to explain a
        destination it refuses.
    volume: `int`
        This client's CamillaDSP percent volume, from `_volumes`, seeding the slider. `None`
        where the daemon could not be read, which renders the slider disabled and unlabelled.
    by_stream: `bool`
        Whether the card sits under a stream header. The chip and the move button are two triggers
        for one menu, and never both at once.
    """
    # Named after the feature-flag constant so flag-gated UI is obvious to the reader.
    FF_DISABLED_VS_MUTE = features.flag_enabled(page.settings, features.PLAYER_SELECTION_KEY, features.FF_DISABLED_VS_MUTE)
    minimized = FF_DISABLED_VS_MUTE and client.muted

    # Two markers: the shared one lets a test count the whole tab, the per-client one addresses a
    # single card.
    stream_row = None
    with ui.card().classes('w-full mb-2').mark(f'player-card player-card-{client.id}') as card:
        mute_cb = None
        # No wrap, so a long name ends in "…" rather than pushing the icons onto a second row.
        with ui.row(wrap=False).classes('items-center justify-between w-full'):
            with ui.row(wrap=False).classes('items-center gap-2 min-w-0'):
                if FF_DISABLED_VS_MUTE:
                    # Marked so a test can address this switch alone: the Sources tab renders one
                    # switch per catalogued source, and `user.find(kind=ui.switch)` clicks every
                    # match.
                    ui.switch(value=not client.muted, on_change=lambda e: _on_enabled_change(page, client, e.value)).mark(
                        f'player-toggle-{client.id}'
                    )
                # A disabled player's name is grayed out to reinforce the "disabled" state; outside an
                # automation its controls stay live since muting is an audio-output decision, not a
                # configuration lock — the player still needs to be configurable for when it's re-enabled.
                name_label = ui.label(client.name).classes('font-medium truncate').mark(f'player-name-{client.id}')
                if minimized:
                    name_label.classes('text-gray-400')
            with ui.row(wrap=False).classes('items-center gap-2 shrink-0'):
                if not FF_DISABLED_VS_MUTE:
                    mute_cb = ui.checkbox(
                        'Mute', value=client.muted, on_change=lambda e: _on_mute_change(page, client.id, e.value)
                    )
                # DSP first (left), then settings (right), both plain material icons. An icon reads
                # as clickable on its own (like the gear), and dropping the bordered circle avoids
                # the sub-pixel oval it rendered at some viewport widths. As two icon buttons with
                # identical props they are the same size by construction — no pixel pinning needed.
                # `sym_o_airwave` (a Material Symbol — hence the `sym_o_` prefix) reads as sound
                # waves, fitting the DSP page.
                # Two markers: the shared one addresses the control on every card, the per-client
                # one a single card. `UserInteraction.click()` fires on every match, and
                # `Element.mark()` splits on whitespace while `ElementFilter` matches any one
                # marker.
                if by_stream:
                    _build_move_button(page, client, assignment, status)
                # DSP and settings stay live on a disabled player outside an automation: muting is an
                # audio-output decision, not a configuration lock, and the player still needs to be
                # configurable for when it's re-enabled.
                (
                    ui.button(on_click=lambda: ui.navigate.to(f'/player/{client.id}/dsp'))
                    .props('icon=sym_o_airwave flat dense round size=sm')
                    .mark(f'player-dsp player-dsp-{client.id}')
                )
                (
                    ui.button(on_click=lambda: _open_settings_dialog(page, client))
                    .props('icon=settings flat dense round size=sm')
                    .mark(f'player-settings player-settings-{client.id}')
                )

        # Stream reassignment stays available on a disabled card; only the volume slider row
        # (meaningless for a muted player) is skipped below.
        if not by_stream:
            stream_row = _build_stream_chip(page, client, assignment, status)

        if not minimized:
            with ui.row(wrap=False).classes('items-center gap-4 w-full'):
                slider = _build_volume_controls(page, client.id, volume, client.host)
                # Not bound when the volume is unknown or the player is in use: `bind_enabled_from`
                # would re-enable the slider as soon as the player reads unmuted, undoing a
                # `set_enabled(False)`.
                if mute_cb is not None and volume is not None and assignment.in_use_by is None:
                    slider.bind_enabled_from(mute_cb, 'value', backward=lambda v: not v)

    if assignment.in_use_by is not None:
        # A player in use on a locked page: every control on the card is disabled, settings too, since
        # latency and the Snapcast volume change the sound. The automation chip unlocks the page.
        if not page._unlocked:
            for element in card.descendants():
                if isinstance(element, DisableableElement):
                    element.set_enabled(False)
        if stream_row is not None:
            with stream_row:
                _build_automation_chip(page, assignment.in_use_by).mark(f'player-automation-{client.id}')


def _build_stream_chip(page: 'Page', client: Player, assignment: _Assignment, status: dict[str, str]) -> ui.row:
    """Renders the `Stream ( AirPlay 2 ⌄ )` row, the by-player grouping's assignment affordance.

    Rendered unconditionally (unlike the volume slider row below it), so stream reassignment
    stays available on a player the operator switched off.

    The chip opens the same menu the by-stream layout opens rather than a `ui.select` of its own,
    since a select over a `dict[id, label]` cannot grey a single option: it either offers a dead
    destination or hides it. The chip's tint carries the current stream's liveness and its tooltip
    states it in words.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    client: `audera.models.player.Player`
        The Snapcast client being rendered.
    assignment: `audera.ui.streamer.pages.players._Assignment`
        The client's stream assignment, from `_assignment`.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    tint = _stream_tint(assignment.stream_id, status)
    refusal = _move_refusal(client, _move_destinations(assignment), status)

    async def _on_move(source_id: str) -> None:
        # By player the card does not move, so the tab is not re-laid-out: a refresh would reseed
        # every volume slider from CamillaDSP and cancel a live drag on another card. The chip
        # repaints itself instead, and only on success, since a failure has already refreshed the
        # tab and deleted these elements.
        nonlocal tint
        if not await _on_stream_change(page, client, source_id, refresh=False):
            return
        text.set_text(label(source_id))
        moved = _stream_tint(source_id, status)
        # Removed by name rather than replaced wholesale, so the chip's shape classes survive.
        chip.classes(remove=tint, add=moved)
        tint = moved
        tip.set_text(_stream_summary(source_id, status))

    with ui.row().classes('items-center gap-x-4 gap-y-2 w-full') as row:
        ui.label('Stream').classes('text-xs text-gray-500 shrink-0 whitespace-nowrap').mark(f'player-stream-label-{client.id}')
        # A `ui.button` rather than a bare `div`, so the refusal below can use `set_enabled(False)`
        # rather than a hand-rolled pointer-events class. `color=None` because the default
        # `'primary'` renders as Quasar's `text-primary`, which sits on the same element as the
        # tint's text colour at equal specificity and wins on stylesheet order.
        chip = (
            ui.button(color=None)
            .props('flat dense no-caps')
            .classes(f'rounded-full px-3 py-1 {tint}')
            .mark(f'player-stream player-stream-{client.id}')
        )
        with chip:
            with ui.row(wrap=False).classes('items-center gap-1'):
                text = (
                    ui.label(label(assignment.stream_id) if assignment.stream_id else _UNASSIGNED_LABEL)
                    .classes('text-sm')
                    .mark(f'player-stream-value-{client.id}')
                )
                ui.icon('expand_more').classes('text-base')
            # Constructed rather than `chip.tooltip(…)`, which appends another tooltip on every
            # call and so cannot be updated in place.
            tip = ui.tooltip(refusal or _stream_summary(assignment.stream_id, status))
            _build_move_menu(page, client, assignment, status, _on_move)

    if refusal:
        chip.set_enabled(False)
    return row


def _build_move_button(
    page: 'Page',
    client: Player,
    assignment: _Assignment,
    status: dict[str, str],
) -> None:
    """Renders the move button, the by-stream grouping's assignment affordance.

    A header-row button, beside its DSP and settings neighbours; a switched-off player still
    appears under its stream header and keeps its move button live, since muting is an
    audio-output decision, not a configuration lock. It is disabled only on `_move_refusal`'s
    grounds (destination validity), never on the player's disabled state.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    client: `audera.models.player.Player`
        The Snapcast client being rendered.
    assignment: `audera.ui.streamer.pages.players._Assignment`
        The client's stream assignment, from `_assignment`.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    with ui.button().props('icon=swap_horiz flat dense round size=sm').mark(f'player-move player-move-{client.id}') as move_btn:
        # By stream a card's position is its assignment, so a move that did not re-lay-out would
        # leave it under the wrong header for up to 10 s.
        _build_move_menu(page, client, assignment, status, lambda id: _on_stream_change(page, client, id, refresh=True))

    refusal = _move_refusal(client, _move_destinations(assignment), status)
    if refusal:
        move_btn.set_enabled(False)
        move_btn.tooltip(refusal)


def _build_move_menu(
    page: 'Page',
    client: Player,
    assignment: _Assignment,
    status: dict[str, str],
    on_move: Callable[[str], object],
) -> None:
    """Renders the move menu, inside whichever element opens it.

    One menu for both groupings, so their destinations, their wording, and their poll latch cannot
    drift. No confirmation step, since the move is a single live RPC and is reversible by another.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    client: `audera.models.player.Player`
        The Snapcast client whose group the menu would move.
    assignment: `audera.ui.streamer.pages.players._Assignment`
        The client's stream assignment, from `_assignment`.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    on_move: `Callable[[str], object]`
        What a row does with the destination it was clicked for. Awaited by NiceGUI's own event
        dispatch, so a coroutine function belongs here.
    """
    with ui.menu() as menu:
        # `ui.label` rather than `ui.item`: the caption is not clickable, and `ui.item` inside a
        # menu reads as clickable.
        ui.label(_stream_caption(assignment.siblings)).classes('px-4 py-2 text-xs text-gray-500')
        for id, label in _move_destinations(assignment).items():
            in_use_by = assignment.playing.name if assignment.playing and id == _plex.SOURCE_ID else ''
            _build_move_menu_item(client, id, label, status, on_move, in_use_by)

    # The menu's own open state, so the 10 s poll cannot destroy an open menu mid-interaction. One
    # event covers both open and close. Every path that refreshes must clear the flag first: left
    # latched by an element the refresh deleted, it freezes the poll for the life of the page.
    def _on_menu_change(e):
        if e.value:
            page._dialog_open = True
        else:
            close_dialog(page)

    menu.on_value_change(_on_menu_change)


def _build_move_menu_item(
    client: Player,
    source_id: str,
    label: str,
    status: dict[str, str],
    on_move: Callable[[str], object],
    in_use_by: str = '',
) -> None:
    """Renders one destination row of a move menu.

    A source Snapserver is not feeding is rendered disabled beside its own status word rather than
    dropped, so a row reading `not running` states why it cannot be picked. The row carries no
    click handler, so the refusal does not rest on `set_enabled(False)` being honoured.

    Parameters
    ----------
    client: `audera.models.player.Player`
        The Snapcast client whose group the row would move.
    source_id: `str`
        The destination source id.
    label: `str`
        The destination's display label.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    on_move: `Callable[[str], object]`
        What the row does with `source_id` when clicked, from `_build_move_menu`.
    in_use_by: `str`
        The name of the automation that uses the destination, such as "Wake up", or `''`.
    """
    if attachable(source_id, status) and not in_use_by:
        ui.menu_item(label, on_click=lambda: on_move(source_id)).mark(f'player-move-{client.id}-{source_id}')
        return

    with ui.menu_item().mark(f'player-move-{client.id}-{source_id}') as item:
        with ui.row(wrap=False).classes('items-center justify-between gap-4 w-full'):
            ui.label(label)
            text, hue = (f'in use by {in_use_by}', 'gray') if in_use_by else stream_state(source_id, status)
            ui.label(text).classes(f'text-sm text-{hue}-500').mark(f'player-move-status-{client.id}-{source_id}')
    item.set_enabled(False)


def _build_automation_chip(page: 'Page', a: Automation | None) -> ui.button:
    """Returns the chip "Wake up until 7:30 AM" in the automation's color, which unlocks the page.

    A tap asks for the household passcode once, then enables every player in use on the page. The
    unlock changes no player.
    """
    assert a is not None and a.run is not None
    until = timeline.until(a)
    body = f'{a.name} plays until {until}. Enter the household passcode to change the players in use.'

    async def _on_unlock() -> None:
        if await unlock(page, 'Players in use', body):
            page._build_players_tab.refresh()

    chip = (
        ui.button(color=None, on_click=_on_unlock)
        .props('flat dense no-caps')
        .classes('rounded-full px-3 py-1 text-sm')
        .style(f'color: var(--auto-{a.color}); background: var(--auto-{a.color}-wash)')
    )
    with chip, ui.row(wrap=False).classes('items-center gap-1'):
        ui.icon('lock_open' if page._unlocked else 'lock').classes('text-base')
        ui.label(f'{a.name} until {until}').classes('whitespace-nowrap')
    return chip


def _release_and_move(snap: SnapserverClient, client: Player, stream_id: str) -> None:
    """Moves the group of `client` onto `stream_id`. Each player in use in the group leaves its run first.

    Blocking; runs through the command queue as one step. A player that leaves a run gets a group of
    its own, so Audera reads the group again before the move.
    """
    in_use = automations.players_in_use(all_automations())
    group_id = client.group_id
    if in_use:
        run.release(client.id, snap)
        groups = {c.id: c.group_id for c in snap.get_clients()}
        group_id = groups.get(client.id, group_id)
        for player_id in in_use:
            if player_id != client.id and groups.get(player_id) == group_id:
                run.release(player_id, snap)
    snap.set_group_stream(group_id, stream_id)


def _release_and_mute(snap: SnapserverClient, client_id: str, muted: bool) -> None:
    """Mutes or unmutes `client_id`. A player in use leaves its run first. Blocking; runs through the command queue."""
    run.release(client_id, snap)
    snap.set_client_volume(client_id, 100, muted=muted)


async def _on_stream_change(page: 'Page', client: Player, stream_id: str, refresh: bool) -> bool:
    """Moves a player's group onto `stream_id`, and returns whether the move landed.

    Snapcast owns the assignment, persisting it in its own `server.json`, so this writes through to
    Snapserver and Audera keeps no replica. A player in use leaves its run first.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    client: `audera.models.player.Player`
        The Snapcast client whose group is being moved.
    stream_id: `str`
        The stream to move the group onto.
    refresh: `bool`
        Whether to re-lay-out the tab afterwards, decided by the caller per grouping. By stream a
        card's position is its assignment, so it must re-render; by player the card stays put and
        repaints its own chip, since a refresh would reseed every volume slider from CamillaDSP and
        cancel a live drag on a different card.

    Returns
    -------
    `bool`
        Whether the move landed. `False` also means the tab has already been refreshed, so a caller
        that repaints in place must not touch its own elements afterwards.
    """
    close_dialog(page)
    try:
        await commands.get().submit(_release_and_move, _snapserver(page.settings), client, stream_id)
    except CommandError as exc:
        notify_failure(f'Could not move {client.name}', exc)
        page._build_players_tab.refresh()
        return False

    ui.notify(f'{client.name} moved to {label(stream_id)}', type='positive', position='top-right')
    if refresh:
        page._build_players_tab.refresh()
    return True


async def _on_mute_change(page: 'Page', client_id: str, muted: bool) -> None:
    """Handles the Mute checkbox in the card header for the default Player Selection experience.

    A player in use leaves its run first. Does not refresh the Players tab afterward, so the volume slider keeps its live
    drag state — see `_reset_snap_volume` for the same rationale.
    """
    try:
        await commands.get().submit(_release_and_mute, _snapserver(page.settings), client_id, muted)
    except CommandError:
        ui.notify('Could not update mute state', type='negative', position='top-right')


async def _on_enabled_change(page: 'Page', client, enabled: bool) -> None:
    """Handles the 'disabled' Player Selection experience's enable/disable switch.

    Toggling off mutes the Snapcast client (the minimized-card state is derived from
    `client.muted` on the next render); toggling on unmutes it. A player in use leaves its run first.
    """
    try:
        await commands.get().submit(_release_and_mute, _snapserver(page.settings), client.id, not enabled)
    except CommandError:
        ui.notify('Could not update player state', type='negative', position='top-right')
    page._build_players_tab.refresh()


def _open_settings_dialog(page: 'Page', client) -> None:
    """Opens a settings popup for renaming, latency, and Snapcast volume reset."""
    page._dialog_open = True

    with ui.dialog() as dialog, ui.card().classes('w-96'):
        ui.label('Settings').classes('font-medium text-lg mb-2')

        name_input = ui.input('Name', value=client.name).classes('w-full')
        latency_input = (
            ui.number('Latency (ms)', value=client.latency_ms, min=-500, max=500, step=1)
            .classes('w-full')
            .props('hint="Adds playback delay."')
        )

        # Snapcast volume is a sidecar kept at 100/0; CamillaDSP controls actual loudness.
        snap_vol = client.volume
        with ui.row().classes('w-full items-start justify-between mt-2'):
            with ui.column().classes('gap-0'):
                ui.label('Snapcast Volume').classes('text-xs')
                current_vol_label = ui.label(f'Current Volume {snap_vol}%').classes('text-xs text-gray-500')
            ui.button('Reset', on_click=lambda c=client, lbl=current_vol_label: _reset_snap_volume(page, c, lbl)).props('dense')

        ui.separator().classes('mt-4 mb-2')
        # No group id: it is an opaque uuid that changes over time, and the stream it identified is
        # already shown on the card.
        with ui.column().classes('text-xs text-gray-500 gap-1'):
            ui.label(f'ID      {client.id}')
            ui.label(f'Host    {client.host}')

        with ui.row().classes('justify-between w-full mt-4'):

            def _on_cancel():
                close_dialog(page)
                dialog.close()

            async def _on_save(c=client, ni=name_input, li=latency_input):
                snap = _snapserver(page.settings)
                try:
                    if ni.value and ni.value != c.name:
                        await commands.get().submit(snap.set_client_name, c.id, ni.value)
                        ui.notify(f'Renamed to "{ni.value}"', type='positive', position='top-right')
                    if li.value is not None and int(li.value) != c.latency_ms:
                        await commands.get().submit(snap.set_client_latency, c.id, int(li.value))
                        ui.notify(f'Latency set to {int(li.value)} ms', type='positive', position='top-right')
                except CommandError as exc:
                    notify_failure('Save failed', exc)

                close_dialog(page)
                dialog.close()
                page._build_players_tab.refresh()

            ui.button('Cancel', on_click=_on_cancel).props('flat dense')
            ui.button('Save', on_click=_on_save).props('dense')

    dialog.on('hide', lambda: close_dialog(page))
    dialog.open()


async def _reset_snap_volume(page: 'Page', client, vol_label=None) -> None:
    """Resets the Snapcast client volume to 100% / unmuted.

    If vol_label is provided (from the settings dialog), its text is updated to
    reflect the new value. The players tab is *not* refreshed so that the CamillaDSP
    volume sliders retain their current visual state.
    """
    try:
        await commands.get().submit(_snapserver(page.settings).set_client_volume, client.id, 100, muted=False)
    except CommandError as exc:
        notify_failure('Could not reset Snapcast volume', exc)
        return
    if vol_label is not None:
        vol_label.set_text('Current Volume 100%')
    ui.notify('Snapcast volume reset to 100%', type='positive', position='top-right')


def _build_volume_controls(
    page: 'Page',
    client_id: str,
    initial_volume: float | None,
    client_host: str = '',
) -> ui.slider:
    """Renders a volume icon, slider, and live value label (routed through CamillaDSP).

    Volume is owned by the CamillaDSP daemon, which persists it durably via its
    ``--statefile``; the slider seeds from the broker cache and writes through CamillaDSP
    via ``update:model-value`` — a Quasar event that fires only on user interaction, not
    on programmatic ``set_value()``, so a broker push cannot echo back to the device.

    The slider's value is bound from ``broker.get().cache.volumes[client_id]`` via NiceGUI's
    binding system (100 ms propagation). Every pushed value is step-aligned via
    ``int(round(…))`` so Quasar does not snap the slider and emit a phantom
    ``update:model-value``.

    Returns the ``ui.slider`` element so the caller can bind its enabled state to the
    Mute checkbox built alongside it in the card header.
    """
    camilla = _camilladsp(client_host) if client_host else _camilladsp('localhost')
    FF_VOLUME_PERC_OR_DB = features.flag_enabled(page.settings, features.VOLUME_KEY, features.FF_VOLUME_PERC_OR_DB)

    async def _persist_and_sync(e) -> None:
        percent = int(e.args)
        try:
            await commands.get().submit(
                apply_volume, page.settings, camilla, client_id, percent, coalesce_key=('volume', client_id)
            )
        except CommandError:
            pass

    unknown = initial_volume is None

    ui.icon('volume_off' if unknown else 'volume_up').classes('text-gray-400')
    slider = (
        ui.slider(min=0, max=100, step=1, value=0 if unknown else int(round(initial_volume)))
        .classes('grow')
        .mark(f'player-volume player-volume-{client_id}')
    )
    slider.on('update:model-value', _persist_and_sync)
    if unknown:
        slider.set_enabled(False)

    def _step_aligned(vol):
        if vol is None:
            return 0
        return int(round(vol))

    try:
        h = broker.get()
        slider.bind_value_from(h.cache.volumes, client_id, backward=_step_aligned)
    except Exception:
        pass

    value_label = ui.label().classes('text-xs text-gray-500 shrink-0 whitespace-nowrap text-right w-16')

    def _text(value: float) -> str:
        if unknown:
            return '—'
        if FF_VOLUME_PERC_OR_DB:
            return f'{camilla.percent_to_db(value):.1f} dB'
        return f'{int(value)}%'

    value_label.bind_text_from(slider, 'value', backward=_text)

    return slider
