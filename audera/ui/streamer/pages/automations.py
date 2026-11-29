"""The Automations page, under Settings: add, change, delete, turn on and turn off automations.

Audera asks for the household passcode before each change (ADR 007). Nothing plays yet.
"""

import asyncio
import datetime
import uuid
from typing import TYPE_CHECKING

import httpx
from nicegui import ui

import audera
from audera.clients import plex
from audera.dal import automations as automations_dal
from audera.dal import plex as plex_dal
from audera.dal import sources as sources_dal
from audera.domains import automations, household
from audera.errors import CommandError
from audera.models.automation import COLORS, DAYS, Automation, Color, Day
from audera.models.plex import Playlist
from audera.ui import components
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages.index import _close_dialog, _notify_failure

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page

NO_PASSCODE_MESSAGE = 'Set a household passcode in Settings to use automations.'
PLEXAMP_OFF_MESSAGE = 'Turn on PlexAmp in Sources to use automations.'
NO_PLEX_MESSAGE = 'Connect Plex, so that Audera can show your playlists.'
EMPTY_MESSAGE = (
    'An automation plays a PlexAmp playlist on the players you choose, on a schedule or when you start it, '
    'and fades the volume in and out.'
)

_PLAY_FOR = [15, 30, 45, 60, 90, 120, 180, 240]
_FADES = {0: 'Off', 5: '5 min', 10: '10 min', 15: '15 min'}
_PLEX_TIMEOUT = 300


def days_label(days: list[Day]) -> str:
    """Returns the days in week order, with three or more days in a row as a range, such as "Mon – Fri"."""
    indexes = sorted(DAYS.index(day) for day in days)
    runs: list[list[int]] = []
    for i in indexes:
        if runs and i == runs[-1][-1] + 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    names = [DAYS[i].capitalize() for i in range(7)]
    return ', '.join(f'{names[r[0]]} – {names[r[-1]]}' if len(r) >= 3 else ', '.join(names[i] for i in r) for r in runs)


def _clock(t: datetime.time | datetime.datetime) -> str:
    return f'{t.hour}:{t.minute:02d}'


def _when_label(a: Automation) -> str:
    if a.starter == 'manual' or a.start is None:
        return f'Manual · {a.play_min} min'
    return f'{days_label(a.days)} · {_clock(a.start)} · {a.play_min} min'


async def render(page: 'Page') -> None:
    """Renders the Automations page: the breadcrumb, then the page body."""
    components.header.render(audera.NAME.capitalize())
    with ui.column().classes('w-full gap-3'):
        with ui.row().classes('items-center justify-between w-full'):
            with ui.row().classes('items-center gap-2 text-sm'):
                ui.link('Settings', '/').classes('text-gray-500 no-underline hover:text-gray-700')
                ui.label('›').classes('text-gray-400')
                ui.label('Automations').classes('text-gray-800 font-medium')
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to('/')).props(
                'flat dense round size=sm aria-label=Back'
            ).mark('automations-back')
        page._build_automations_page()  # type: ignore


def build(page: 'Page') -> None:
    """Renders the page body: an Info callout for a blocked state, or the automation cards."""
    if not household.has_passcode():
        components.callout.info(NO_PASSCODE_MESSAGE)
        return
    if 'PlexAmp' not in sources_dal.get_enabled():
        components.callout.info(PLEXAMP_OFF_MESSAGE)
        return
    if plex_dal.get_token() is None:
        with components.callout.info(NO_PLEX_MESSAGE):
            button = ui.button('Connect Plex').props('dense').classes('mt-1').mark('connect-plex')
            button.on_click(lambda: _on_connect_plex(page, button))
        return

    try:
        all_ = automations_dal.get_all()
    except CommandError as exc:
        _notify_failure('Could not read the automations', exc)
        return
    if not all_:
        components.callout.info(EMPTY_MESSAGE)
    with ui.row().classes('w-full justify-end'):
        ui.button('+ Add automation', on_click=lambda: _on_edit(page, None)).props('flat dense').mark('add-automation')
    players = {p.id: p.name for p in broker.get().cache.clients}
    for a in all_:
        _build_card(page, a, players)


def _build_card(page: 'Page', a: Automation, players: dict[str, str]) -> None:
    """Renders one automation's card: the switch and the name on the left, Edit on the right."""
    with ui.card().classes(f'w-full mb-2 border-l-4 border-{a.color}-500').mark(f'automation-card automation-{a.id}'):
        with ui.row(wrap=False).classes('items-center justify-between w-full'):
            with ui.row(wrap=False).classes('items-center gap-2 min-w-0'):
                switch = ui.switch(value=a.enabled).mark(f'automation-toggle-{a.id}')
                ui.label(a.name).classes('font-medium truncate')
            ui.button(icon='settings', on_click=lambda: _on_edit(page, a)).props(
                f'flat dense round size=sm aria-label="Edit {a.name}"'
            ).mark(f'automation-edit-{a.id}')
        ui.label(_when_label(a)).classes('text-sm text-gray-500')
        names = ', '.join(players.get(player_id, 'Unknown player') for player_id in a.player_ids)
        ui.label(f'{names} · {a.playlist.title}').classes('text-sm text-gray-500')

    async def _on_switch(e) -> None:
        if e.value == a.enabled:
            return
        if not await _unlock(page, a.name):
            switch.set_value(a.enabled)
            return
        await _save(page, a.model_copy(update={'enabled': e.value}))

    switch.on_value_change(_on_switch)


async def _unlock(page: 'Page', title: str) -> bool:
    """Asks for the passcode while the page holds its refreshes."""
    page._dialog_open = True
    try:
        return await components.passcode.ask(title)
    finally:
        _close_dialog(page)


async def _save(page: 'Page', a: Automation) -> bool:
    """Saves `a` after the save rule, and shows the rule's notice when the rule fails."""
    try:
        others = await asyncio.to_thread(automations_dal.get_all)
        automations.validate(a, others)
        await commands.get().submit(automations_dal.save, a)
    except ValueError as exc:
        ui.notify(str(exc), type='negative', position='top-right')
        page._build_automations_page.refresh()
        return False
    except CommandError as exc:
        _notify_failure('Could not save the automation', exc)
        page._build_automations_page.refresh()
        return False
    page._build_automations_page.refresh()
    return True


async def _on_edit(page: 'Page', a: Automation | None) -> None:
    """Asks for the passcode, then opens the editor for `a`, or for a new automation."""
    if not await _unlock(page, a.name if a else 'Add automation'):
        return
    _open_editor(page, a)


def _open_editor(page: 'Page', a: Automation | None) -> None:
    """Opens the editor dialog. Save, Delete and Cancel close it."""
    page._dialog_open = True
    all_ = automations_dal.get_all()
    others = [other for other in all_ if a is None or other.id != a.id]
    state: dict = {
        'color': a.color if a else automations.next_color(all_),
        'days': list(a.days) if a else ['mon', 'tue', 'wed', 'thu', 'fri'],
        'playlist': a.playlist if a else None,
    }
    used = {other.color for other in others}

    with ui.dialog() as dialog, ui.card().classes('w-96'):
        ui.label(a.name if a else 'New automation').classes('font-medium text-lg')
        name = ui.input('Name', value=a.name if a else '').classes('w-full').mark('automation-name')

        _color_row(state, used)

        ui.label('Starter').classes('text-sm text-gray-500')
        starter = ui.toggle({'schedule': 'Schedule', 'manual': 'Manual'}, value=a.starter if a else 'schedule').mark(
            'automation-starter'
        )
        start = _schedule_fields(a, state, starter)

        play_for = ui.select({m: f'{m} min' for m in _PLAY_FOR}, label='Play for', value=a.play_min if a else 45)
        play_for.classes('w-full').mark('automation-play-for')
        ui.label('Fade in').classes('text-sm text-gray-500')
        fade_in = ui.toggle(_FADES, value=a.fade_in_min if a else 0).mark('automation-fade-in')
        ui.label('Fade out').classes('text-sm text-gray-500')
        fade_out = ui.toggle(_FADES, value=a.fade_out_min if a else 0).mark('automation-fade-out')
        ui.label('Volume').classes('text-sm text-gray-500')
        volume = ui.slider(min=0, max=100, value=a.volume if a else 35).props('label').mark('automation-volume')

        ui.label('Players').classes('text-sm text-gray-500')
        player_boxes = {
            p.id: ui.checkbox(p.name, value=bool(a and p.id in a.player_ids)).mark(f'automation-player-{p.id}')
            for p in broker.get().cache.clients
        }

        _playlist_field(state)

        async def _on_save() -> None:
            if not (name.value or '').strip():
                ui.notify('Enter a name.', type='negative', position='top-right')
                return
            player_ids = [player_id for player_id, box in player_boxes.items() if box.value]
            if not player_ids:
                ui.notify('Choose at least one player.', type='negative', position='top-right')
                return
            if state['playlist'] is None:
                ui.notify('Choose a playlist.', type='negative', position='top-right')
                return
            is_schedule = starter.value == 'schedule'
            updated = Automation(
                id=a.id if a else uuid.uuid4().hex,
                name=name.value.strip(),
                enabled=a.enabled if a else True,
                starter=starter.value,
                days=[day for day in DAYS if day in state['days']] if is_schedule else [],
                start=datetime.time.fromisoformat(start.value) if is_schedule and start.value else None,
                play_min=play_for.value,
                fade_in_min=fade_in.value,
                fade_out_min=fade_out.value,
                volume=int(volume.value),
                player_ids=player_ids,
                playlist=state['playlist'],
                color=state['color'],
            )
            if await _save(page, updated):
                dialog.close()

        async def _on_delete() -> None:
            assert a is not None
            try:
                await commands.get().submit(automations_dal.delete, a.id)
            except CommandError as exc:
                _notify_failure('Could not delete the automation', exc)
                return
            dialog.close()
            page._build_automations_page.refresh()

        with ui.row(wrap=False).classes('w-full items-center mt-4'):
            if a is not None:
                ui.button('Delete', on_click=_on_delete).props('flat dense color=negative').mark('automation-delete')
            ui.space()
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button('Save', on_click=_on_save).props('dense').mark('automation-save')

    dialog.on('hide', lambda: _close_dialog(page))
    dialog.open()


def _color_row(state: dict, used: set[Color]) -> None:
    """Renders the color buttons. A color that another automation uses is dimmed."""
    ui.label('Color').classes('text-sm text-gray-500')
    buttons: dict[str, ui.button] = {}

    def _pick(color: str) -> None:
        state['color'] = color
        for c, button in buttons.items():
            button.props('icon=check aria-pressed=true' if c == color else 'icon=none aria-pressed=false')

    with ui.row().classes('gap-2'):
        for color in COLORS:
            button = ui.button(on_click=lambda c=color: _pick(c)).props(
                f'round dense unelevated size=sm aria-label={color.capitalize()}'
            )
            button.classes(f'bg-{color}-500' + (' opacity-30' if color in used else ''))
            buttons[color] = button.mark(f'automation-color-{color}')
    _pick(state['color'])


def _schedule_fields(a: Automation | None, state: dict, starter: ui.toggle) -> ui.input:
    """Renders the days and the start, which show only for a Schedule, and returns the start field."""

    def _toggle_day(day: Day, button: ui.button) -> None:
        if day in state['days']:
            state['days'].remove(day)
            button.props(remove='unelevated').props('outline aria-pressed=false')
        else:
            state['days'].append(day)
            button.props(remove='outline').props('unelevated aria-pressed=true')

    with ui.column().classes('gap-2 w-full') as fields:
        ui.label('Days').classes('text-sm text-gray-500')
        with ui.row().classes('gap-1'):
            for day in DAYS:
                day_button = ui.button(day.capitalize()).props('dense size=sm').mark(f'automation-day-{day}')
                day_button.on_click(lambda d=day, b=day_button: _toggle_day(d, b))
                day_button.props('unelevated aria-pressed=true' if day in state['days'] else 'outline aria-pressed=false')
        start = (
            ui.input('Start', value=a.start.strftime('%H:%M') if a and a.start else '06:45')
            .props('type=time')
            .mark('automation-start')
        )
    fields.bind_visibility_from(starter, 'value', lambda v: v == 'schedule')
    return start


def _playlist_field(state: dict) -> None:
    """Renders the playlist button, which opens the playlist picker."""
    ui.label('Playlist').classes('text-sm text-gray-500')
    button = ui.button(state['playlist'].title if state['playlist'] else 'Choose a playlist')
    button.props('outline dense icon-right=arrow_drop_down').classes('w-full').mark('automation-playlist')

    async def _on_choose() -> None:
        chosen = await _choose_playlist()
        if chosen is not None:
            state['playlist'] = chosen
            button.set_text(chosen.title)

    button.on_click(_on_choose)


async def _choose_playlist() -> Playlist | None:
    """Opens the playlist picker with a search field, and returns the playlist that the user chooses."""
    token = plex_dal.get_token()
    try:
        client = plex.PlexClient(token or '')
        server = await asyncio.to_thread(client.server)
        playlists = await asyncio.to_thread(client.playlists, server)
    except (httpx.HTTPError, LookupError):
        ui.notify('Audera could not get the playlists from Plex.', type='negative', position='top-right')
        return None

    with ui.dialog() as dialog, ui.card().classes('w-96'):
        ui.label('Playlist').classes('font-medium text-lg')
        search = ui.input('Search').classes('w-full').mark('playlist-search')
        with ui.column().classes('w-full gap-0 max-h-96 overflow-y-auto'):
            for p in playlists:
                hours, minutes = divmod(p.duration_ms // 60000, 60)
                length = f'{hours} h {minutes:02d} min' if hours else f'{minutes} min'
                with ui.item(on_click=lambda p=p: dialog.submit(p)).classes('w-full').mark(f'playlist-{p.key}') as item:
                    with ui.item_section():
                        ui.item_label(p.title)
                        ui.item_label(f'{p.tracks} tracks · {length}').props('caption')
                item.bind_visibility_from(search, 'value', lambda v, t=p.title: not v or v.lower() in t.lower())
        with ui.row().classes('justify-end w-full'):
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
    chosen = await dialog
    dialog.delete()
    return chosen


async def _on_connect_plex(page: 'Page', button: ui.button) -> None:
    """Runs the Plex PIN sign-in, and keeps the account token for the playlists."""
    button.disable()
    try:
        pin_id, code = await asyncio.to_thread(plex.create_pin)
    except httpx.HTTPError:
        ui.notify('Audera could not reach Plex. Try again.', type='negative', position='top-right')
        button.enable()
        return
    ui.navigate.to(plex.auth_url(code), new_tab=True)
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _PLEX_TIMEOUT
    while loop.time() < deadline and not button.is_deleted:
        await asyncio.sleep(2)
        try:
            token = await asyncio.to_thread(plex.poll_pin, pin_id)
        except httpx.HTTPError:
            continue  # a transient error; ask again
        if token:
            try:
                await commands.get().submit(plex_dal.save_token, token)
            except CommandError as exc:
                _notify_failure('Could not save the Plex token', exc)
                break
            page._build_automations_page.refresh()
            return
    if not button.is_deleted:
        button.enable()
