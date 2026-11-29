"""Household passcode fields and dialogs (ADR 007)."""

import asyncio

from nicegui import ui

from audera.domains import household

WRONG_PASSCODE = 'The passcode is not correct.'


def field(label: str) -> ui.input:
    """Returns a hidden digit field, which opens the number keypad on a phone."""
    return (
        ui.input(label, password=True).props('inputmode=numeric pattern="[0-9]*" maxlength=8 autocomplete=off').classes('w-full')
    )


async def ask(title: str, body: str = 'Enter the household passcode.', action: str = 'Unlock') -> bool:
    """Asks for the household passcode, and returns `True` after the right passcode.

    Returns `False` when the user cancels. A wrong passcode shows `WRONG_PASSCODE` under the field
    and keeps the dialog open.
    """
    with ui.dialog() as dialog, ui.card().classes('w-80'):
        ui.label(title).classes('font-medium text-lg')
        ui.label(body).classes('text-sm text-gray-500')
        digits = field('Passcode').props('autofocus').mark('passcode')

        async def _on_unlock() -> None:
            if await asyncio.to_thread(household.check_passcode, digits.value or ''):
                dialog.submit(True)
            else:
                digits.props(f'error error-message="{WRONG_PASSCODE}"')

        digits.on('keydown.enter', _on_unlock)
        with ui.row().classes('justify-end w-full mt-2'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button(action, on_click=_on_unlock).props('dense').mark('passcode-unlock')
    result = await dialog
    dialog.delete()
    return result is True
