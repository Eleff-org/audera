"""The Sources tab of the streamer app: turn each audio source on or off."""

import asyncio
import logging
import time
from typing import TYPE_CHECKING

from nicegui import ui

from audera.dal import automations as automations_dal
from audera.dal import sources as sources_dal
from audera.domains import automations, household
from audera.domains.sources import CATALOG, SourceDefinition, attachable, default_source, toggle
from audera.errors import CommandError, StorageError
from audera.models.player import Player
from audera.models.settings import Settings
from audera.ui import components
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages import _plex
from audera.ui.streamer.pages._clients import _snapserver
from audera.ui.streamer.pages._shared import (
    close_dialog,
    connected,
    enabled_ids,
    label,
    notify_failure,
    status_dot,
    stream_state,
)
from audera.ui.streamer.pages.automations import READ_FAILED

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page

logger = logging.getLogger(__name__)

# `sources_dal` is imported as a module so that `sources_dal.PATH` resolves at call time, which
# lets the tests redirect it. `domains.sources.toggle` carries the same convention for
# `conf.SNAPSERVER_CONF` and `system.systemctl`.


# How long to keep asking a restarted Snapserver for its stream status before rendering the
# Sources tab anyway, and how long to sleep between asks.
_READY_TIMEOUT = 20.0


_READY_INTERVAL = 0.5


_LAST_SOURCE_MESSAGE = 'At least one audio source must stay enabled.'


_INTERRUPTION_MESSAGE = 'Applying this will briefly interrupt playback on all players.'


_NO_LIVE_DESTINATION_MESSAGE = 'No other enabled source is running, so Snapserver will reassign these players itself.'


# What the chip reads for a flow that exists but raised when queried.
_SETUP_REQUIRED = 'setup required'


# The catalog's only post-enable configuration flow, keyed on `SourceDefinition.setup`. Inlined
# rather than tabled: one discriminator, one pair of `_plex` handlers.
_SETUP_FLOW = 'plex_claim'


def adopt_running_sources(page: 'Page') -> None:
    """Seeds the enabled source set from the streams Snapserver is serving, once, when nothing has
    been recorded yet.

    Called once from `Page.load()` rather than from a render path.

    `dal.sources.get_enabled()` degrades an absent `sources.json` to `DEFAULT_ENABLED`, which is
    only correct for a flashed device. An in-place upgrade inherits a conf naming sources this code
    never recorded, and since the enabled set is the only input to the conf rewrite, the first
    toggle of any source would truncate those streams out of `/etc/snapserver.conf` without the
    disable path's reassignment safeguard firing.

    Writes only on a successful, non-empty intersection with `CATALOG`. An unreachable Snapserver,
    or one naming no catalogued stream, leaves the file absent so the next load retries.
    `dal.sources.adopt` re-checks both preconditions.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    """
    if sources_dal.is_recorded():
        return
    status = _stream_status(page)
    sources_dal.adopt([source.id for source in CATALOG if source.id in status])


def build_sources_tab(page: 'Page') -> None:
    """Renders the Sources tab: one card per catalogued audio source, with a live status and an
    enable/disable toggle.

    Called by `Page._build_sources_tab`, the `@ui.refreshable` method that owns the refresh
    target (so refreshes are keyed per `Page` instance).

    Not polled: `render()`'s 10 s timer refreshes the Players tab only, since polling here would
    cancel the claim flow's own timers every tick. The statuses are refreshed at load, after each
    toggle, and at claim completion.
    """
    enabled = enabled_ids()
    status = _stream_status(page)
    for source in CATALOG:
        _build_source_card(page, source, enabled, status)


def _remaining_ids(source_id: str) -> list[str]:
    """Returns the enabled source ids that would survive disabling `source_id`.

    Parameters
    ----------
    source_id: `str`
        The source id about to be disabled.
    """
    return [id for id in enabled_ids() if id != source_id]


def _stream_status(page: 'Page') -> dict[str, str]:
    """Returns Snapserver's own status word per stream id, or `{}` when it is unreachable.

    Prefers the broker cache when the broker is running. Falls back to a direct Snapserver call for
    callers that run before the broker starts (``adopt_running_sources``).

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    """
    try:
        return broker.get().cache.stream_status
    except Exception:
        pass
    try:
        return _snapserver(page.settings).get_stream_status()
    except Exception:
        return {}


def _await_snapserver(page: 'Page') -> None:
    """Blocks until a restarted Snapserver answers `Server.GetStatus` again, or the deadline passes.

    `systemctl restart snapserver` returns once systemd has forked the process, not once it is
    serving, so the JSON-RPC socket refuses connections for seconds afterwards and a refresh inside
    that window renders every enabled source `not running`.

    A non-empty status is the readiness signal, which is sound because of `CATALOG`'s rule 2: the
    conf this restart just loaded always names at least one stream, so `{}` means unreachable.

    Returns rather than raises on timeout, since `not running` is then the correct status.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    """
    deadline = time.monotonic() + _READY_TIMEOUT
    while True:
        try:
            if _snapserver(page.settings).get_stream_status():
                return
        except Exception:
            pass
        if time.monotonic() >= deadline:
            return
        time.sleep(_READY_INTERVAL)


def _setup_state(source: SourceDefinition) -> str | None:
    """Returns `source`'s pending-setup status label, or `None` when nothing is pending.

    The only seam through which the render path queries a setup flow. Reached only for enabled
    sources, so a device whose only enabled source is AirPlay makes no systemd calls to render this
    tab.

    Parameters
    ----------
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being rendered.
    """
    if not source.setup:
        return None
    if sources_dal.get_setup(source.id).get('complete'):
        # A recorded completion outranks the flow, whose probes read what the device does now. A
        # reprovision stops the source's units, which makes every live probe report the setup as
        # undone. The record is discarded when the source is disabled.
        return None
    if source.setup != _SETUP_FLOW:
        # Fail open: this build has no flow for the discriminator, so the card shows the stream's
        # real status rather than staying in `setup required`.
        return None
    try:
        return _plex.setup_state()
    except Exception:
        # Fail closed: a flow that raised reports nothing about whether it is done.
        return _SETUP_REQUIRED


def _build_source_card(
    page: 'Page',
    source: SourceDefinition,
    enabled: list[str],
    status: dict[str, str],
) -> None:
    """Renders one audio source's card.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being rendered.
    enabled: `list[str]`
        The enabled source ids.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    is_enabled = source.id in enabled
    # Resolved once, so the card's status and the setup panel below it agree within a render.
    pending = _setup_state(source) if is_enabled else None
    # The "at least one enabled" guard as an affordance: the last switch is disabled before the
    # click rather than refused afterwards. `_toggle_source` and `_disable_source` re-check it.
    is_last = is_enabled and len(enabled) == 1

    # Two markers: the per-source one addresses a single card, and the shared one lets a test
    # subtract the whole tab (`.not_within(marker='source-card')`).
    with ui.card().classes('w-full mb-2').mark(f'source-card source-card-{source.id}'):
        with ui.row().classes('items-center justify-between w-full'):
            with ui.row().classes('items-center gap-2'):
                ui.label(source.label).classes('font-medium')
                # A source the user turned off shows no status. A pending setup stays a word,
                # since it asks the user to act.
                if pending:
                    ui.label(pending).classes('text-sm text-amber-500').mark(f'source-status-{source.id}')
                elif is_enabled:
                    status_dot(*stream_state(source.id, status)).mark(f'source-status-{source.id}')
            with ui.row().classes('items-center gap-2'):
                spinner = ui.spinner(size='sm')
                spinner.set_visibility(False)
                switch = ui.switch(value=is_enabled).mark(f'source-toggle-{source.id}')
                if is_last:
                    switch.set_enabled(False)
                    switch.tooltip(_LAST_SOURCE_MESSAGE)

        ui.label(source.description).classes('text-sm text-gray-500')

        if is_enabled and source.setup == _SETUP_FLOW:
            _plex.build_setup_panel(page, pending)

    async def _on_change(e) -> None:
        # The claim-in-flight refusal below reverts the switch, which re-enters here; a change back
        # to the rendered state is never a click.
        if e.value == is_enabled:
            return
        if page._claim_in_flight:
            ui.notify(
                'Finish or cancel the PlexAmp setup before changing sources.',
                type='warning',
                position='top-right',
            )
            # Revert rather than refresh, because refreshing would delete the claim flow's
            # elements and cancel its timers.
            switch.set_value(is_enabled)
            return
        # The busy state is never restored; every terminal path below refreshes the tab, rebuilding
        # this card from the state that landed.
        switch.set_enabled(False)
        spinner.set_visibility(True)
        await _toggle_source(page, source, e.value)

    # Registered after construction rather than passed to `ui.switch(on_change=…)`: the handler
    # closes over `switch` and `spinner`, and post-construction registration keeps the initial
    # value from firing it.
    switch.on_value_change(_on_change)


async def _toggle_source(page: 'Page', source: SourceDefinition, enable: bool) -> None:
    """Routes a source toggle to the enable or disable choreography.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being toggled.
    enable: `bool`
        The switch's new value.
    """
    if enable:
        await _enable_source(page, source)
        return

    # Stops the disable dialog from opening with an empty destination list. It is racy against a
    # second browser tab, so `_disable_source_write` re-reads it inside the queue; only that
    # re-read enforces the invariant.
    if len(_remaining_ids(source.id)) == 0:
        ui.notify(_LAST_SOURCE_MESSAGE, type='warning', position='top-right')
        page._build_sources_tab.refresh()
        return

    if source.id == _plex.SOURCE_ID and not await _unlock_plexamp_off(page):
        page._build_sources_tab.refresh()
        return

    players = await asyncio.to_thread(_attached_players, page, source.id)
    if not players:
        await _disable_source(page, source, None)
        return

    # Read here rather than in the dialog builder, which is synchronous. The dialog needs it to
    # withhold a destination Snapserver is not feeding, which would mis-route the listeners
    # silently.
    status = await asyncio.to_thread(_stream_status, page)
    _open_disable_dialog(page, source, players, _remaining_ids(source.id), status)


async def _unlock_plexamp_off(page: 'Page') -> bool:
    """Asks for the household passcode before PlexAmp turns off, when an automation is on.

    Returns `False` when the user cancels. Asks for no passcode when no automation is on, or when
    no passcode is set. Shows a notice, and asks as when an automation is on, when Audera cannot
    read the automations. `_disable_source_write` turns off the automations with PlexAmp.
    """
    try:
        any_on = automations.any_enabled(await asyncio.to_thread(automations_dal.get_all))
    except StorageError as exc:
        notify_failure(READ_FAILED, exc)
        any_on = True  # the file can hold an automation that is on
    if not any_on:
        return True
    if not await asyncio.to_thread(household.has_passcode):
        return True
    page._dialog_open = True
    try:
        return await components.passcode.ask(
            'Turn off PlexAmp',
            'Audera turns off all automations when PlexAmp turns off. Enter the household passcode.',
            'Turn off',
        )
    finally:
        close_dialog(page)


def _enable_source_write(source: SourceDefinition) -> None:
    """DAL write + toggle.apply, atomic in one callable through the command queue."""
    enabled = sources_dal.set_enabled(source.id, True)
    toggle.apply(source, True, enabled)


async def _enable_source(page: 'Page', source: SourceDefinition) -> None:
    """Enables a source: records the intent, re-renders the conf, starts its units, restarts Snapserver.

    The data-access layer goes first because the enabled set is the intent and everything
    `toggle.apply` writes is derived from it. The set it returns is passed through rather than read
    back, so the conf cannot be rendered from a set other than the one just recorded.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being enabled.
    """
    ui.notify(f'Enabling {source.label}. {_INTERRUPTION_MESSAGE}', type='warning', position='top-right')

    try:
        await commands.get().submit(_enable_source_write, source)
    except (CommandError, RuntimeError) as exc:
        if source.id in sources_dal.get_enabled():
            notify_failure(f'{source.label} is enabled, but applying it failed', exc)
        else:
            notify_failure(f'Could not enable {source.label}', exc)
        page._build_sources_tab.refresh()
        return

    await asyncio.to_thread(_await_snapserver, page)
    # Readiness used a direct Snapserver call; the Sources tab reads stream_status from the
    # broker cache. Reseed so the success refresh does not paint pre-restart statuses.
    await broker.reseed()

    ui.notify(f'{source.label} enabled', type='positive', position='top-right')
    page._build_sources_tab.refresh()


def _disable_source_write(
    source: SourceDefinition,
    destination: str | None,
    settings: Settings,
) -> bool:
    """Re-check invariants, reassign groups, DAL write + toggle.apply, through the command queue."""
    enabled = enabled_ids()
    if source.id not in enabled:
        return False
    if len(enabled) == 1:
        raise RuntimeError(_LAST_SOURCE_MESSAGE)

    if destination is not None:
        snap = _snapserver(settings)
        for group in snap.get_groups():
            if group.stream_id == source.id:
                snap.set_group_stream(group.id, destination)

    if source.id == _plex.SOURCE_ID:
        try:
            automations.turn_off_all()  # in the same write, so a Cancel in the disable dialog changes nothing
        except StorageError as exc:
            logger.warning('PlexAmp turns off, but Audera could not turn off the automations: %s', exc)
    remaining = _record_disabled(source.id)
    toggle.apply(source, False, remaining)
    return True


async def _disable_source(page: 'Page', source: SourceDefinition, destination: str | None) -> None:
    """Disables a source: moves its listeners, records the intent, re-renders the conf, stops its units.

    In order: reassign listeners, record the intent, re-render the conf, `disable --now` the units,
    restart Snapserver. Reassignment is the only abort point, since after the conf is written the
    stream no longer exists to reassign anyone off; every step from there on rolls forward.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being disabled.
    destination: `str | None`
        The source id to move this stream's groups to, or `None` when nothing is listening.
    """
    enabled = enabled_ids()
    if source.id not in enabled:
        page._build_sources_tab.refresh()
        return
    if len(enabled) == 1:
        ui.notify(_LAST_SOURCE_MESSAGE, type='warning', position='top-right')
        page._build_sources_tab.refresh()
        return

    ui.notify(f'Disabling {source.label}. {_INTERRUPTION_MESSAGE}', type='warning', position='top-right')

    try:
        did_work = await commands.get().submit(_disable_source_write, source, destination, page.settings)
    except (CommandError, RuntimeError) as exc:
        if source.id not in sources_dal.get_enabled():
            notify_failure(f'{source.label} is disabled, but applying it failed', exc)
        else:
            notify_failure(f'Could not disable {source.label}', exc)
        page._build_sources_tab.refresh()
        return

    if not did_work:
        page._build_sources_tab.refresh()
        return

    await asyncio.to_thread(_await_snapserver, page)
    await broker.reseed()

    ui.notify(f'{source.label} disabled', type='positive', position='top-right')
    page._build_sources_tab.refresh()


def _record_disabled(source_id: str) -> list[str]:
    """Records a source as disabled, discards its setup record, and returns the remaining ids.

    The record outranks the live probes while a source is enabled, so keeping it across a disable
    would let a re-enabled source render as set up without anything having checked. Both writes
    happen in one call, on the near side of the choreography's single abort point.

    Blocking, and called through `asyncio.to_thread`.

    Parameters
    ----------
    source_id: `str`
        The source id being disabled.
    """
    remaining = sources_dal.set_enabled(source_id, False)
    sources_dal.clear_setup(source_id)
    return remaining


def _attached_players(page: 'Page', source_id: str) -> list[Player]:
    """Returns the connected Snapcast clients currently listening to `source_id`.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source_id: `str`
        The source being disabled.
    """
    snap = _snapserver(page.settings)
    try:
        group_ids = {group.id for group in snap.get_groups() if group.stream_id == source_id}
        clients = snap.get_clients()
    except Exception:
        # An unreachable Snapserver has no listeners to strand, so the disable proceeds without
        # the dialog.
        return []
    return [client for client in connected(clients) if client.group_id in group_ids]


def _open_disable_dialog(
    page: 'Page',
    source: SourceDefinition,
    players: list[Player],
    remaining: list[str],
    status: dict[str, str],
) -> None:
    """Asks where to move a source's listeners before disabling it.

    Only running survivors are offered, since a destination Snapserver is not feeding routes the
    listeners into silence. When none is running the dialog says so and the disable proceeds
    without an explicit reassignment; Snapserver then moves the groups to `default_source` at the
    next client connect.

    Parameters
    ----------
    page: `audera.ui.streamer.pages.Page`
        An instance of the streamer dashboard app.
    source: `audera.domains.sources.SourceDefinition`
        The catalog entry being disabled.
    players: `list[audera.models.player.Player]`
        The connected clients listening to the source.
    remaining: `list[str]`
        The source ids that survive the disable.
    status: `dict[str, str]`
        Snapserver's status word per stream id, from `_stream_status`.
    """
    page._dialog_open = True
    # Latched by whichever path closes the dialog first, so the `hide` the browser emits on a
    # programmatic close does not re-run the decision.
    state = {'handled': False}

    with ui.dialog() as dialog, ui.card().classes('w-96'):
        ui.label(f'Disable {source.label}').classes('font-medium text-lg mb-2')

        names = ', '.join(player.name for player in players)
        verb = 'is' if len(players) == 1 else 'are'
        ui.label(f'{names} {verb} listening to {source.label}.').classes('text-sm')

        live = [id for id in remaining if attachable(id, status)]
        destination = None
        if live:
            ui.label('Move to').classes('text-xs text-gray-500 mt-2')
            destination = (
                ui.select(
                    # Maps id -> label and submits the id. The two differ for Spotify, so
                    # `set_group_stream(gid, 'Spotify Connect')` mis-routes silently.
                    {id: label(id) for id in live},
                    # The destination Snapserver would pick on its own. Derived from the live
                    # subset, since a value absent from the options renders blank.
                    value=default_source(live),
                )
                .classes('w-full')
                .mark('disable-destination')
            )
        else:
            ui.label(_NO_LIVE_DESTINATION_MESSAGE).classes('text-sm text-amber-500 mt-2').mark('disable-no-destination')

        ui.label(_INTERRUPTION_MESSAGE).classes('text-xs text-gray-500 mt-2')

        def _dismiss():
            if state['handled']:
                return
            state['handled'] = True
            close_dialog(page)
            page._build_sources_tab.refresh()

        with ui.row().classes('justify-between w-full mt-4'):

            def _on_cancel():
                # Closed first, then dismissed, so the `hide` this raises in the browser arrives
                # after `state['handled']` is latched and the refresh happens only once.
                dialog.close()
                _dismiss()

            async def _on_confirm():
                state['handled'] = True
                close_dialog(page)
                dialog.close()
                await _disable_source(page, source, destination.value if destination is not None else None)

            ui.button('Cancel', on_click=_on_cancel).props('flat dense')
            (ui.button('Disable', on_click=_on_confirm).props('dense').mark('disable-confirm'))

    dialog.on('hide', _dismiss)
    dialog.open()
