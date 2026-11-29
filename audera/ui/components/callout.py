"""The Info callout: a blue box that shows an empty or blocked state of a page."""

from nicegui import ui


def info(html: str) -> ui.column:
    """Renders an Info callout with `html` as its text, and returns its column.

    The caller can hide the column, or add a button to it with `with callout:`.
    """
    with (
        ui.column()
        .classes('w-full gap-1 border-l-4 border-blue-500 rounded px-3 py-2')
        .style('background-color: rgba(59, 130, 246, 0.1)') as column
    ):
        with ui.row().classes('items-center gap-1.5'):
            ui.icon('info').classes('text-blue-600 text-base')
            ui.label('Info').classes('text-sm font-semibold text-gray-800')
        ui.html(html).classes('text-sm text-gray-700')
    return column
