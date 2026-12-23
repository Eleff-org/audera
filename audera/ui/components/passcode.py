"""The household passcode page, its fields and dialog, and the browser's cookie. See `audera.domains.household` for the rule."""

import asyncio

from nicegui import ui

from audera.domains import household
from audera.errors import CommandError
from audera.ui.components import theme

WRONG_PASSCODE = 'The passcode is not correct.'
READ_FAILED = 'Audera could not read the settings.'

COOKIE = 'audera-passcode'

_MAX_AGE = 12 * 60 * 60


def _digits(label: str | None = None) -> ui.input:
    """Returns a masked field for 4 to 8 digits, which opens the number keypad on a phone.

    A text field that the CSS masks, because Firefox on Android ignores `inputmode` on a password field.
    """
    return ui.input(label).props('inputmode=numeric mask=######## autocomplete=off').classes('audera-digits')


def remember(token: str) -> None:
    """Opens the web app to the calling browser for 12 hours, until the passcode that `token` comes from changes."""
    ui.run_javascript(
        f'document.cookie = "{COOKIE}={token}; Max-Age={_MAX_AGE}; Path=/; SameSite=Lax"',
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
        token = await asyncio.to_thread(household.check_passcode, digits.value or '')
        if token is not None:
            remember(token)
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


async def ask(title: str, body: str, action: str) -> str | None:
    """Asks for the household passcode in a dialog with an `action` button, and returns the digits that match it.

    The dialog shows an error under the field and stays open until the digits match. Returns `None`
    when the user cancels, also during the check.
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
        problem = error().mark('passcode-error')

        async def _on_submit() -> None:
            entered = digits.value or ''
            try:
                token = await asyncio.to_thread(household.check_passcode, entered)
            except CommandError:
                problem.set_text(READ_FAILED)
                return
            if token is None:
                problem.set_text(WRONG_PASSCODE)
            elif dialog.value:  # the user can cancel during the check
                dialog.submit(entered)

        digits.on('keydown.enter', _on_submit)
        with ui.row().classes('justify-end items-center w-full gap-[18px] mt-[18px]'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button(action, on_click=_on_submit).props('dense').mark('passcode-submit')
    entered = await dialog
    dialog.delete()
    return entered
