"""The Settings tab of the streamer app."""

import asyncio
import datetime
from typing import TYPE_CHECKING

from nicegui import ui

from audera.dal import automations as automations_dal
from audera.dal import balance as balance_dal
from audera.dal import settings as settings_dal
from audera.domains import automations, household
from audera.errors import CommandError
from audera.models.balance import ReferenceBalance
from audera.ui import components, features
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages._clients import _camilladsp
from audera.ui.streamer.pages._shared import all_automations, apply_volume, close_dialog, notify_failure, status_dot

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page


def _at_reference() -> bool:
    """Whether every connected player currently sits at its recorded reference volume.

    ``False`` when no balance is saved, when no player is connected, or when any connected player
    is missing from the balance or off its recorded percent.
    """
    if not balance_dal.exists():
        return False
    try:
        ref = balance_dal.get().volumes
    except CommandError:
        return False
    cache = broker.get().cache
    connected = [player for player in cache.clients if player.connected]
    if not connected:
        return False
    return all(player.id in ref and cache.volumes.get(player.id) == ref[player.id] for player in connected)


def build_settings_tab(page: 'Page') -> None:
    """Renders the Settings tab — a reference-balance section, then one single-select button group
    per registered UX feature."""
    ui.label('Reference balance').classes('text-lg font-medium mb-2')
    ui.label('Save and restore the current volume balance across all connected players.').classes('text-sm text-gray-500 mb-2')
    # Indicator left, Save/Restore right, on one fixed-height row so the buttons stay put whether
    # or not the indicator is lit.
    with ui.row().classes('mb-4 w-full items-center justify-between h-9'):
        with ui.row().classes('gap-1 items-center').mark('reference-status'):
            if _at_reference():
                ui.icon('circle').classes('text-green-500 text-xs')
                ui.label('Listening at reference').classes('text-sm text-gray-500')
        with ui.row().classes('gap-2'):
            ui.button('Save', on_click=lambda: _on_save_reference_balance(page)).mark('save-reference')
            restore = ui.button('Restore', on_click=lambda: _on_restore_reference_balance(page)).mark('restore-reference')
            restore.set_enabled(balance_dal.exists())

    _build_passcode_section(page)
    _build_automations_row()

    ui.label('Features').classes('text-lg font-medium mb-2')
    for feature in features.FEATURES:
        ui.label(feature.label).classes('text-sm text-gray-500')
        ui.toggle(
            {option.value: option.label for option in feature.options},
            value=features.selected(page.settings, feature.key),
            on_change=lambda e, key=feature.key: _on_feature_change(page, key, e.value),
        ).classes('mb-4')


def _build_passcode_section(page: 'Page') -> None:
    """Renders the household passcode section: "Passcode set" on the left, Set or Change on the right."""
    ui.label('Household passcode').classes('text-lg font-medium mb-2')
    ui.label('Audera asks for it before anyone changes an automation.').classes('text-sm text-gray-500 mb-2')
    is_set = household.has_passcode()
    with ui.row().classes('mb-4 w-full items-center justify-between h-9'):
        with ui.row().classes('gap-1 items-center').mark('passcode-status'):
            if is_set:
                status_dot('Passcode set', 'green')
                ui.label('Passcode set').classes('text-sm text-gray-500')
        ui.button('Change' if is_set else 'Set', on_click=lambda: open_passcode_dialog(page, is_set)).mark('set-passcode')


def _automations_status(now: datetime.datetime) -> tuple[str, str | None]:
    """Returns the Automations row's text at `now`, and its dot hue or `None` for no dot."""
    try:
        all_ = automations_dal.get_all()
    except CommandError:
        return 'Audera could not read the automations.', None
    playing = automations.playing(all_)
    if playing is not None:
        return f'{playing.name} is playing', 'green'
    found = automations.next_start(all_, now)
    if found is not None:
        a, at = found
        return f'{a.name} plays next, {at:%a} at {automations.clock(at)}', 'gray'
    if automations.any_enabled(all_):
        return 'No Schedule is on', None
    return 'No automation is on', None


def _build_automations_row() -> None:
    """Renders the Automations row: a status on the left, and Open on the right."""
    ui.label('Automations').classes('text-lg font-medium mb-2')
    text, hue = _automations_status(datetime.datetime.now())
    with ui.row().classes('mb-4 w-full items-center justify-between h-9'):
        with ui.row().classes('gap-1 items-center').mark('automations-status'):
            if hue is not None:
                status_dot(text, hue)
            ui.label(text).classes('text-sm text-gray-500')
        ui.button('Open', on_click=lambda: ui.navigate.to('/automations')).mark('open-automations')


def open_passcode_dialog(page: 'Page', is_set: bool) -> None:
    """Opens the dialog that sets the household passcode, or changes it after the current passcode."""
    page._dialog_open = True
    with ui.dialog() as dialog, ui.card().classes('w-96 gap-0'):
        ui.label('Household passcode').classes('text-lg font-medium mb-1')
        instructions = (
            'Enter the current passcode, then choose a new passcode of 4 to 8 digits.'
            if is_set
            else 'Choose a passcode of 4 to 8 digits.'
        )
        ui.label(instructions).classes('text-sm text-gray-500')
        with ui.column().classes('w-full gap-[14px] mt-[14px]'):
            current = components.passcode.field('Current passcode').mark('current-passcode') if is_set else None
            new = components.passcode.field('New passcode').mark('new-passcode')
            confirm = components.passcode.field('Confirm new passcode').mark('confirm-passcode')
        problem = components.passcode.error().style('min-height: 0').mark('passcode-error')

        async def _on_save() -> None:
            problem.set_text('')
            if current is not None and not await asyncio.to_thread(household.check_passcode, current.value):
                problem.set_text(components.passcode.WRONG_PASSCODE)
                return
            if new.value != confirm.value:
                problem.set_text('The passcodes do not match.')
                return
            try:
                await commands.get().submit(household.set_passcode, new.value)
            except ValueError:
                problem.set_text('Enter 4 to 8 digits.')
                return
            except CommandError as exc:
                notify_failure('Could not save the household passcode', exc)
                return
            ui.notify('Saved the household passcode.', type='positive', position='top-right')
            dialog.close()
            page._build_settings_tab.refresh()

        with ui.row().classes('justify-end items-center w-full gap-[18px] mt-[18px]'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button('Save', on_click=_on_save).props('dense').mark('save-passcode')

    dialog.on('hide', lambda: close_dialog(page))
    dialog.open()


async def _on_feature_change(page: 'Page', key: str, value: str) -> None:
    """Persists a feature-option selection and refreshes the Players tab to reflect it."""
    try:
        page.settings = await commands.get().submit(settings_dal.set_feature, key, value)
    except CommandError:
        ui.notify('Could not save settings', type='negative', position='top-right')
        page._build_players_tab.refresh()
        return
    page._build_players_tab.refresh()


async def _on_save_reference_balance(page: 'Page') -> None:
    """Snapshots the current per-player volume balance and persists it as the reference balance."""
    volumes = {player_id: percent for player_id, percent in broker.get().cache.volumes.items() if percent is not None}
    ref = ReferenceBalance(volumes=volumes)
    try:
        await commands.get().submit(balance_dal.save, ref)
    except CommandError:
        ui.notify('Could not save reference balance', type='negative', position='top-right')
        return
    ui.notify('Saved reference balance', type='positive', position='top-right')
    page._build_settings_tab.refresh()


async def _on_restore_reference_balance(page: 'Page') -> None:
    """Re-applies the saved reference balance to every connected player it names that no automation uses, skipping the rest."""
    try:
        ref = await asyncio.to_thread(balance_dal.get)
    except CommandError:
        ui.notify('Could not read reference balance', type='negative', position='top-right')
        return

    in_use = automations.players_in_use(await asyncio.to_thread(all_automations))
    connected = [player for player in broker.get().cache.clients if player.connected]
    restored = 0
    for player in connected:
        percent = ref.volumes.get(player.id)
        if percent is None or player.id in in_use:
            continue
        try:
            await commands.get().submit(
                apply_volume,
                page.settings,
                _camilladsp(player.host),
                player.id,
                percent,
                coalesce_key=('volume', player.id),
            )
        except CommandError:
            continue
        restored += 1

    page._build_players_tab.refresh()
    ui.notify(
        f'Restored balance for {restored} player{"" if restored == 1 else "s"}',
        type='positive',
        position='top-right',
    )
