"""Notices: a colored wash that shows an empty or blocked state of a page, with no bar, icon or title."""

from typing import Literal

from nicegui import ui

Kind = Literal['info', 'warning', 'error', 'note', 'important']


def show(html: str, kind: Kind = 'info') -> ui.column:
    """Renders a notice with `html` as its text, in the wash of `kind`, and returns its column.

    Use `warning` for a state that asks the user to act, and `info` otherwise. The caller can hide the
    column, or add a button to it with `with notice:`. A button keeps the underline style.
    """
    with ui.column().classes('audera-notice w-full gap-1').style(f'background: var(--{kind}-wash)') as column:
        ui.html(html)
    return column.mark(f'notice-{kind}')
