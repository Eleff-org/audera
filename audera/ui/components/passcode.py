"""The household passcode page, its fields and dialog, and the browser's cookie. See `audera.domains.household` for the rule."""

import asyncio

from nicegui import ui

from audera.domains import household
from audera.ui.components import theme

WRONG_PASSCODE = 'The passcode is not correct.'

COOKIE = 'audera-passcode'

_MAX_AGE = 12 * 60 * 60


def _digits(label: str | None = None) -> ui.input:
    """Returns a masked field for 4 to 8 digits, which opens the number keypad on a phone.

    A text field that the CSS masks, because Firefox on Android ignores `inputmode` on a password field.
    """
    return ui.input(label).props('inputmode=numeric mask=######## autocomplete=off').classes('audera-digits')


def remember() -> None:
    """Opens the web app to the calling browser for 12 hours, until the household passcode changes."""
    ui.run_javascript(
        f'document.cookie = "{COOKIE}={household.browser_token()}; Max-Age={_MAX_AGE}; Path=/; SameSite=Lax"',
    )


def page() -> None:
    """Renders the passcode page, which continues the loading screen: "Audera" moves up, and the passcode shows below.

    The right passcode opens the page at the same address. After a reset, any entry does.
    """
    theme.apply_passcode_page()
    with ui.element('main').classes('audera-gate'):
        ui.label('Audera').classes('audera-loading-word')
        with ui.element('div').classes('audera-gate-form') as form:
            message = ui.label('Enter the household passcode').props('role=status').mark('passcode-message')
            with ui.element('div').classes('audera-gate-entry'):
                digits = _digits().props('autofocus borderless dense hide-bottom-space aria-label="Household passcode"')
                digits.mark('passcode')
                submit = ui.button('Open').props('flat').mark('passcode-open')

    async def _on_open() -> None:
        is_open = not await asyncio.to_thread(household.has_passcode)
        if is_open or await asyncio.to_thread(household.check_passcode, digits.value or ''):
            remember()
            ui.navigate.reload()
            return
        message.set_text(WRONG_PASSCODE)
        form.classes('text-red-500')
        digits.set_value('')
        digits.run_method('focus')

    digits.on('keydown.enter', _on_open)
    submit.on_click(_on_open)


def field(label: str) -> ui.input:
    """Returns a passcode field with its label above, as in a form."""
    return _digits(label).props('stack-label').classes('w-full audera-passcode')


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
            _digits()
            .props('autofocus borderless dense hide-bottom-space aria-label=Passcode')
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
