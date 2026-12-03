"""Household passcode fields and dialogs. See `audera.domains.household` for the rule."""

import asyncio

from nicegui import ui

from audera.domains import household

WRONG_PASSCODE = 'The passcode is not correct.'

_DIGITS = 'inputmode=numeric pattern="[0-9]*" maxlength=8 autocomplete=off'


def field(label: str) -> ui.input:
    """Returns a hidden digit field with its label above, which opens the number keypad on a phone."""
    return ui.input(label, password=True).props(f'{_DIGITS} stack-label').classes('w-full audera-passcode')


def error() -> ui.label:
    """Returns the red line that shows a passcode error, empty until the caller sets its text."""
    return ui.label().classes('w-full audera-error')


async def ask(title: str, body: str = 'Enter the household passcode.', action: str = 'Unlock') -> bool:
    """Asks for the household passcode, and returns `True` after the right passcode.

    Returns `False` when the user cancels. A wrong passcode shows `WRONG_PASSCODE` under the field
    and keeps the dialog open.
    """
    with ui.dialog() as dialog, ui.card().classes('w-96 gap-0'):
        ui.label(title).classes('text-lg font-medium mb-1')
        ui.label(body).classes('text-sm text-gray-500')
        digits = (
            ui.input(password=True, password_toggle_button=False)
            .props(f'{_DIGITS} autofocus borderless dense hide-bottom-space aria-label=Passcode')
            .classes('audera-pin')
            .mark('passcode')
        )
        wrong = error().mark('passcode-error')

        async def _on_unlock() -> None:
            if await asyncio.to_thread(household.check_passcode, digits.value or ''):
                dialog.submit(True)
            else:
                wrong.set_text(WRONG_PASSCODE)

        digits.on('keydown.enter', _on_unlock)
        with ui.row().classes('justify-end items-center w-full gap-[18px] mt-[18px]'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button(action, on_click=_on_unlock).props('dense').mark('passcode-unlock')
    result = await dialog
    dialog.delete()
    return result is True
