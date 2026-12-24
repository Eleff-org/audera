"""The Settings tab of the streamer app."""

import asyncio
from typing import TYPE_CHECKING

from nicegui import ui

from audera.dal import balance as balance_dal
from audera.dal import settings as settings_dal
from audera.domains import automations, household
from audera.errors import CommandError
from audera.models.balance import ReferenceBalance
from audera.ui import components, features
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages._clients import _camilladsp
from audera.ui.streamer.pages._shared import (
    all_automations,
    apply_volume,
    close_dialog,
    connected,
    notify_failure,
    status_dot,
)

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page


_PASSCODE_CHANGED = 'Another browser changed the passcode. Audera did not save your change.'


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
    players = connected(cache.clients)
    if not players:
        return False
    return all(player.id in ref and cache.volumes.get(player.id) == ref[player.id] for player in players)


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

    ui.label('Features').classes('text-lg font-medium mb-2')
    for feature in features.FEATURES:
        ui.label(feature.label).classes('text-sm text-gray-500')
        ui.toggle(
            {option.value: option.label for option in feature.options},
            value=features.selected(page.settings, feature.key),
            on_change=lambda e, key=feature.key: _on_feature_change(page, key, e.value),
        ).classes('mb-4')


def _build_passcode_section(page: 'Page') -> None:
    """Renders the household passcode section: "Passcode set" on the left, Set or Turn off and Change on the right."""
    ui.label('Household passcode').classes('text-lg font-medium mb-2')
    ui.label('When a passcode is set, Audera asks for it once every 12 hours in each browser.').classes(
        'text-sm text-gray-500 mb-2'
    )
    is_set = household.has_passcode()
    with ui.row().classes('mb-4 w-full items-center justify-between h-9'):
        with ui.row().classes('gap-1 items-center').mark('passcode-status'):
            if is_set:
                status_dot('Passcode set', 'green')
                ui.label('Passcode set').classes('text-sm text-gray-500')
        with ui.row().classes('gap-2'):
            if is_set:
                ui.button('Turn off', on_click=lambda: _on_turn_off_passcode(page)).mark('turn-off-passcode')
            ui.button('Change' if is_set else 'Set', on_click=lambda: open_passcode_dialog(page, is_set)).mark('set-passcode')


async def _on_turn_off_passcode(page: 'Page') -> None:
    """Removes the household passcode after the user enters it. The dialog closes before Audera sends the command."""
    client = ui.context.client  # the save refreshes the tab, which deletes the button that this runs in
    page._dialog_open = True
    digits = await components.passcode.ask(
        'Turn off the household passcode',
        'Audera stops asking for a passcode in every browser. Enter the current passcode.',
        'Turn off',
    )
    close_dialog(page)
    if digits is None:
        return
    with client:
        try:
            turned_off = await commands.get().submit(household.turn_off_passcode, digits)
        except CommandError as exc:
            notify_failure('Could not turn off the household passcode', exc)
            return
        if not turned_off:
            ui.notify(_PASSCODE_CHANGED, type='negative', position='top-right')
            return
        ui.notify('Turned off the household passcode.', type='positive', position='top-right')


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
            client = ui.context.client  # the save refreshes the tab, which deletes this dialog
            problem.set_text('')
            digits, entered = new.value, '' if current is None else current.value
            if digits != confirm.value:
                problem.set_text('The passcodes do not match.')
                return
            if not household.is_valid(digits):
                problem.set_text('Enter 4 to 8 digits.')
                return
            try:
                matches = await asyncio.to_thread(household.check_passcode, entered) is not None
            except CommandError:
                problem.set_text(components.passcode.READ_FAILED)
                return
            if not matches:
                problem.set_text(
                    'A passcode is already set. Cancel, then select Change.'
                    if current is None
                    else components.passcode.WRONG_PASSCODE
                )
                return
            if not dialog.value:
                return  # the user canceled during the check
            dialog.close()
            with client:
                try:
                    token = await commands.get().submit(household.set_passcode, digits, entered)
                except CommandError as exc:
                    notify_failure('Could not save the household passcode', exc)
                    return
                if token is None:
                    ui.notify(_PASSCODE_CHANGED, type='negative', position='top-right')
                    return
                components.passcode.remember(token)  # this browser stays open
                ui.notify('Saved the household passcode.', type='positive', position='top-right')

        with ui.row().classes('justify-end items-center w-full gap-[18px] mt-[18px]'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button('Save', on_click=_on_save).props('dense').mark('save-passcode')

    dialog.open()
    # Not on 'hide', which arrives after the close, when the user can have the next dialog open.
    dialog.on_value_change(lambda: close_dialog(page))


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
    restored = 0
    for player in connected(broker.get().cache.clients):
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
