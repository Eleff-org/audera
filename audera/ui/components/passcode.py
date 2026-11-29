"""Household passcode fields and dialogs (ADR 007)."""

from nicegui import ui

WRONG_PASSCODE = 'The passcode is not correct.'


def field(label: str) -> ui.input:
    """Returns a hidden digit field, which opens the number keypad on a phone."""
    return (
        ui.input(label, password=True).props('inputmode=numeric pattern=[0-9]* maxlength=8 autocomplete=off').classes('w-full')
    )
