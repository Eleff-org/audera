"""The Automations page, under Settings: add, change, delete, turn on and turn off automations.

Audera asks for the household passcode once, when the page opens (see `audera.domains.household`).
After that, nothing on the page asks again. Start plays a Manual automation; the switch stops a run.
"""

import asyncio
import datetime
import uuid
from typing import TYPE_CHECKING, Literal

import httpx
from nicegui import ui
from nicegui.client import ClientConnectionTimeout

import audera
from audera.clients import plex
from audera.dal import automations as automations_dal
from audera.dal import plex as plex_dal
from audera.dal import sources as sources_dal
from audera.domains import automations, household
from audera.domains.automations import run, timeline
from audera.domains.sources.catalog import PLEXAMP
from audera.errors import CommandError, StorageError
from audera.models.automation import COLORS, DAYS, Automation, Color, Day
from audera.models.plex import Playlist
from audera.ui import components
from audera.ui.streamer import broker, commands
from audera.ui.streamer.pages._clients import _plexamp, _snapserver
from audera.ui.streamer.pages._shared import close_dialog, notify_failure, unlock

if TYPE_CHECKING:
    from audera.ui.streamer.pages import Page

NO_PASSCODE_MESSAGE = 'Set a household passcode in Settings to use automations.'
PLEXAMP_OFF_MESSAGE = 'Turn on PlexAmp in Sources to use automations.'
NO_PLEX_MESSAGE = 'Connect Plex, so that Audera can show your playlists.'
LOCKED_MESSAGE = 'Enter the household passcode to see the automations.'
EMPTY_MESSAGE = (
    'An automation plays a PlexAmp playlist on a group of players. Automations start manually or at a scheduled time.'
)

SETTINGS_URL = '/?tab=Settings'
READ_FAILED = 'Audera could not read the automations'

_PLAY_FOR = [15, 30, 45, 60, 90, 120, 180, 240]
_FADES = {0: 'Off', 5: '5 min', 10: '10 min', 15: '15 min'}
_PLEX_TIMEOUT = 300
_CONNECT_TIMEOUT = 30

Blocked = Literal['no-passcode', 'plexamp-off', 'no-plex']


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


def _when_label(a: Automation) -> str:
    if a.starter == 'manual' or a.start is None:
        return f'Manual · {a.play_min} min'
    return f'{days_label(a.days)} · {automations.clock(a.start)} · {a.play_min} min'


async def render(page: 'Page') -> None:
    """Renders the Automations page: the breadcrumb and the page body, then asks for the household passcode.

    NiceGUI sends the page only when this coroutine waits for the connection, so the dialog opens after
    the connection. The body shows nothing while the dialog is open.
    """
    components.header.render(audera.NAME.capitalize())
    with ui.column().classes('w-full gap-3'):
        with ui.row().classes('items-center justify-between w-full'):
            with ui.row().classes('items-center gap-2 text-sm'):
                ui.link('Settings', SETTINGS_URL).classes('text-gray-500 no-underline hover:text-gray-700')
                ui.label('›').classes('text-gray-400')
                ui.label('Automations').classes('text-gray-800 font-medium')
            ui.button(icon='arrow_back', on_click=lambda: ui.navigate.to(SETTINGS_URL)).props(
                'flat dense round size=sm aria-label=Back'
            ).mark('automations-back')
        page._dialog_open = True  # the body shows nothing until the passcode dialog closes
        page._build_automations_page()  # type: ignore
    client = ui.context.client
    try:
        await client.connected(timeout=_CONNECT_TIMEOUT)
    except ClientConnectionTimeout:
        return
    if await asyncio.to_thread(_blocked_state) is not None:
        close_dialog(page)  # the body already shows the blocked state, which ignores the hold
        return
    await unlock(page, 'Automations')
    page._build_automations_page.refresh()


def _blocked_state() -> Blocked | None:
    """Returns why the page cannot show the automations yet, or `None`. The passcode protects nothing in a blocked state."""
    if not household.has_passcode():
        return 'no-passcode'
    if PLEXAMP not in sources_dal.get_enabled():
        return 'plexamp-off'
    if plex_dal.get_token() is None:
        return 'no-plex'
    return None


def build(page: 'Page') -> None:
    """Renders the page body: a notice for a blocked state, nothing or the locked notice before the passcode, or the cards."""
    blocked = _blocked_state()
    if blocked is not None:
        _build_blocked(page, blocked)
        return
    if not page._unlocked:
        if not page._dialog_open:
            with components.callout.show(LOCKED_MESSAGE, 'warning'):
                ui.button('Unlock', on_click=lambda: _on_unlock(page)).props('dense').mark('automations-unlock')
        return

    try:
        all_ = automations_dal.get_all()
    except CommandError as exc:
        notify_failure('Could not read the automations', exc)
        return
    if not all_:
        components.callout.show(EMPTY_MESSAGE)
    with ui.row().classes('w-full justify-end'):
        ui.button('+ Add automation', on_click=lambda: _open_editor(page, None)).props('flat dense').mark('add-automation')
    players = {p.id: p.name for p in broker.get().cache.clients}
    for a in all_:
        _build_card(page, a, players)


def _build_blocked(page: 'Page', blocked: Blocked) -> None:
    """Renders the notice for a blocked state, with the button that opens the fix."""
    if blocked == 'no-passcode':
        with components.callout.show(NO_PASSCODE_MESSAGE, 'warning'):
            _notice_button('Set passcode', f'{SETTINGS_URL}&passcode=set').mark('set-passcode-link')
    elif blocked == 'plexamp-off':
        with components.callout.show(PLEXAMP_OFF_MESSAGE, 'warning'):
            _notice_button('Go to Sources', '/?tab=Sources').mark('go-to-sources')
    else:
        with components.callout.show(NO_PLEX_MESSAGE, 'warning'):
            button = ui.button('Connect Plex').props('dense').mark('connect-plex')
            link = ui.link("Didn't open? Click here to authorize with Plex", '#', new_tab=True).classes('text-sm mt-1')
            link.mark('connect-plex-link').set_visibility(False)
            button.on_click(lambda: _on_connect_plex(page, button, link))


async def _on_unlock(page: 'Page') -> None:
    """Asks for the household passcode again, after the user canceled the first dialog."""
    if await unlock(page, 'Automations'):
        page._build_automations_page.refresh()


def _notice_button(text: str, url: str) -> ui.button:
    """Returns a button under a notice's text, which opens `url`."""
    return ui.button(text, on_click=lambda: ui.navigate.to(url)).props('dense')


def _build_card(page: 'Page', a: Automation, players: dict[str, str]) -> None:
    """Renders one automation's card: the switch and the name on the left, Edit on the right."""
    card = (
        ui.card()
        .classes('w-full mb-3 gap-0 px-4 py-[14px] border-l-4 rounded-none')
        .style(f'border-left-color: var(--auto-{a.color})')
    )
    with card.mark(f'automation-card automation-{a.id}'):
        with ui.row(wrap=False).classes('items-center justify-between w-full'):
            with ui.row(wrap=False).classes('items-center gap-[10px] min-w-0'):
                switch = ui.switch(value=a.enabled).props('dense').mark(f'automation-toggle-{a.id}')
                ui.label(a.name).classes('font-medium truncate')
            with ui.row(wrap=False).classes('items-center gap-2 shrink-0'):
                if a.starter == 'manual' and a.enabled and a.run is None:
                    ui.button(icon='play_arrow', on_click=lambda: _on_start(page, a)).props(
                        f'flat dense round size=sm aria-label="Start {a.name}"'
                    ).mark(f'automation-start-{a.id}')
                ui.button(icon='settings', on_click=lambda: _open_editor(page, a)).props(
                    f'flat dense round size=sm aria-label="Edit {a.name}"'
                ).mark(f'automation-edit-{a.id}')
        with ui.row(wrap=False).classes('items-center justify-between w-full mt-[10px]'):
            ui.label(_when_label(a)).classes('text-sm')
            if a.run is not None:
                ui.label(f'Plays until {timeline.until(a)}').classes('rounded-full px-3 py-1 text-sm shrink-0').style(
                    f'color: var(--auto-{a.color}); background: var(--auto-{a.color}-wash)'
                ).mark(f'automation-until-{a.id}')
        names = ', '.join(players.get(player_id, 'Unknown player') for player_id in a.player_ids)
        shuffle = ' · Shuffle' if a.shuffle else ''
        ui.label(f'{names} · {a.playlist.title}{shuffle}').classes('text-sm text-gray-500 mt-1')

    async def _on_switch(e) -> None:
        if e.value == a.enabled:
            return
        await _save(page, a.model_copy(update={'enabled': e.value}))
        page._build_automations_page.refresh()  # a failed save resets the switch

    switch.on_value_change(_on_switch)


async def _on_start(page: 'Page', a: Automation) -> None:
    """Starts the Manual automation `a`, with no passcode, or shows why Audera cannot start it."""
    plex_client = plex.PlexClient(await asyncio.to_thread(plex_dal.get_token) or '')
    clients = (_snapserver(page.settings), _plexamp(page.settings), plex_client)
    try:
        await commands.get().submit(run.start, a.id, datetime.datetime.now(), *clients)
    except ValueError as exc:
        ui.notify(str(exc), type='negative', position='top-right')
        return
    except (CommandError, httpx.HTTPError, LookupError) as exc:
        notify_failure(f'Audera could not start {a.name}', exc)
        return
    page._build_automations_page.refresh()


async def _save(page: 'Page', a: Automation) -> bool:
    """Saves `a` after the save rule, and shows the rule's notice when the rule fails.

    Does not refresh the page, so that an open editor keeps its entries under the notice.
    """
    try:
        await commands.get().submit(automations.save, a)
    except ValueError as exc:
        ui.notify(str(exc), type='negative', position='top-right')
        return False
    except CommandError as exc:
        notify_failure('Could not save the automation', exc)
        return False
    return True


def _open_editor(page: 'Page', a: Automation | None) -> None:
    """Opens the editor dialog. Save, Delete and Cancel close it. The playlist picker opens in the same dialog.

    Shows a notice, and opens no editor, when Audera cannot read the automations.
    """
    try:
        all_ = automations_dal.get_all()
    except StorageError as exc:
        notify_failure(READ_FAILED, exc)
        return
    page._dialog_open = True
    others = [other for other in all_ if a is None or other.id != a.id]
    state: dict = {
        'color': a.color if a else automations.next_color(all_),
        'days': list(a.days) if a else ['mon', 'tue', 'wed', 'thu', 'fri'],
        'playlist': a.playlist if a else None,
    }

    with ui.dialog() as dialog, ui.card().classes('w-96'):
        with ui.column().classes('w-full gap-[14px]') as form:
            ui.label(a.name if a else 'New automation').classes('font-medium text-lg')
            name = ui.input('Name', value=a.name if a else '').props('stack-label').classes('w-full').mark('automation-name')
            with _field('Color'):
                _color_row(state, {other.color: other.name for other in others})
            with _field('Starter'):
                starter = _segmented({'schedule': 'Schedule', 'manual': 'Manual'}, a.starter if a else 'schedule')
                starter.mark('automation-starter')
            start = _schedule_fields(a, state, starter)
            play_for = ui.select({m: f'{m} min' for m in _PLAY_FOR}, label='Play for', value=a.play_min if a else 45)
            play_for.props('stack-label').classes('w-full').mark('automation-play-for')
            with _field('Fade in'):
                fade_in = _segmented(_FADES, a.fade_in_min if a else 0).mark('automation-fade-in')
            with _field('Fade out'):
                fade_out = _segmented(_FADES, a.fade_out_min if a else 0).mark('automation-fade-out')
            with _field('Volume'), ui.row(wrap=False).classes('w-full items-center gap-[10px]'):
                volume = ui.slider(min=0, max=100, value=a.volume if a else 35).classes('grow').mark('automation-volume')
                readout = ui.label().classes('font-mono text-xs w-[38px] text-right')
                readout.bind_text_from(volume, 'value', lambda v: f'{int(v)}%')  # PlexAmp's own 0–100 volume, never dB
            with _field('Players'):
                player_boxes = {
                    p.id: ui.checkbox(p.name, value=bool(a and p.id in a.player_ids))
                    .props('dense')
                    .classes('audera-check')
                    .mark(f'automation-player-{p.id}')
                    for p in broker.get().cache.clients
                    if p.connected or (a is not None and p.id in a.player_ids)
                }
            with _field('Playlist'):
                playlist_field, playlist_title = _playlist_field(state)
                shuffle = ui.switch('Shuffle', value=a.shuffle if a else False).props('dense').mark('automation-shuffle')
            actions = ui.row(wrap=False).classes('w-full items-center gap-[18px] mt-1')
        picker = ui.column().classes('w-full gap-0')
        picker.set_visibility(False)
        playlist_field.on('click', lambda: _open_picker(state, form, picker, playlist_title))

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
            try:
                start_at = datetime.time.fromisoformat(start.value or '') if is_schedule else None
            except ValueError:
                ui.notify('Choose a start time.', type='negative', position='top-right')
                return
            updated = Automation(
                id=a.id if a else uuid.uuid4().hex,
                name=name.value.strip(),
                enabled=a.enabled if a else True,
                starter=starter.value,
                days=[day for day in DAYS if day in state['days']] if is_schedule else [],
                start=start_at,
                play_min=play_for.value,
                fade_in_min=fade_in.value,
                fade_out_min=fade_out.value,
                volume=int(volume.value),
                player_ids=player_ids,
                playlist=state['playlist'],
                shuffle=shuffle.value,
                color=state['color'],
            )
            if await _save(page, updated):
                _close_editor()

        async def _on_delete() -> None:
            assert a is not None
            try:
                await commands.get().submit(automations.delete, a.id)
            except ValueError as exc:
                ui.notify(str(exc), type='negative', position='top-right')
                return
            except CommandError as exc:
                notify_failure('Could not delete the automation', exc)
                return
            _close_editor()

        def _close_editor() -> None:
            # The refresh deletes the dialog before its 'hide' event arrives, so clear the hold here.
            dialog.close()
            close_dialog(page)
            page._build_automations_page.refresh()

        with actions:
            if a is not None:
                ui.button('Delete', on_click=_on_delete).props('flat dense').mark('automation-delete')
            ui.space()
            ui.button('Cancel', on_click=dialog.close).props('flat dense')
            ui.button('Save', on_click=_on_save).props('dense').mark('automation-save')

    dialog.on('hide', lambda: close_dialog(page))
    dialog.open()


def _field(label: str) -> ui.column:
    """Returns a form field's column, with its small label above the control that the caller adds."""
    with ui.column().classes('w-full gap-1') as column:
        ui.label(label).classes('text-xs text-gray-500')
    return column


def _segmented(options: dict, value: object) -> ui.toggle:
    """Returns a segmented control that fills its row."""
    return ui.toggle(options, value=value).props('spread').classes('w-full audera-seg')


def _color_row(state: dict, used_by: dict[Color, str]) -> None:
    """Renders the color swatches. A color that another automation uses shows its name as the tooltip."""
    swatches: dict[str, ui.element] = {}

    def _pick(color: str) -> None:
        state['color'] = color
        for c, swatch in swatches.items():
            swatch.props(f'aria-pressed={"true" if c == color else "false"}')

    with ui.row().classes('gap-[6px]'):
        for color in COLORS:
            swatch = ui.element('button').classes('audera-swatch').style(f'background: var(--auto-{color})')
            swatch.props(f'type=button aria-label={color.capitalize()}')
            if color in used_by:
                swatch.props(f'title="Used by {used_by[color]}"')
            swatch.on('click', lambda c=color: _pick(c))
            swatches[color] = swatch.mark(f'automation-color-{color}')
    _pick(state['color'])


def _schedule_fields(a: Automation | None, state: dict, starter: ui.toggle) -> ui.input:
    """Renders the days and the start, which show only for a Schedule, and returns the start field."""

    def _toggle_day(day: Day, chip: ui.html) -> None:
        if day in state['days']:
            state['days'].remove(day)
        else:
            state['days'].append(day)
        chip.props(f'aria-pressed={"true" if day in state["days"] else "false"}')

    with ui.column().classes('gap-[14px] w-full') as fields:
        with _field('Days'), ui.row().classes('gap-0'):
            for day in DAYS:
                chip = ui.html(day.capitalize(), tag='button').classes('audera-day').mark(f'automation-day-{day}')
                chip.props(f'type=button aria-pressed={"true" if day in state["days"] else "false"}')
                chip.on('click', lambda d=day, c=chip: _toggle_day(d, c))
        start = (
            # The browser's time field: a phone opens its time picker and shows AM/PM in the phone's format.
            ui.input('Start', value=a.start.strftime('%H:%M') if a and a.start else '06:45')
            .props('type=time stack-label')
            .classes('w-full')
            .mark('automation-start')
        )
    fields.bind_visibility_from(starter, 'value', lambda v: v == 'schedule')
    return start


def _playlist_field(state: dict) -> tuple[ui.element, ui.label]:
    """Returns the playlist row and its title label. The row shows the chosen playlist's title and an arrow."""
    with ui.element('div').classes('audera-picker w-full').props('role=button tabindex=0') as row:
        title = ui.label(_playlist_title(state)).classes('grow')
        ui.label('▾').classes('text-gray-500')
    return row.mark('automation-playlist'), title.mark('automation-playlist-title')


def _playlist_title(state: dict) -> str:
    """Returns the chosen playlist's title, or "Choose a playlist" when the user chose none."""
    return state['playlist'].title if state['playlist'] else 'Choose a playlist'


def _length(duration_ms: int) -> str:
    hours, minutes = divmod(duration_ms // 60000, 60)
    return f'{hours} h {minutes:02d} min' if hours else f'{minutes} min'


async def _open_picker(state: dict, form: ui.column, picker: ui.column, title: ui.label) -> None:
    """Shows the playlist picker in place of the form: one row for each playlist, then Cancel and Choose.

    Shows "Loading playlists…" on the row during the Plex lookup, and ignores a second tap until the lookup ends.
    """
    if state.get('loading'):
        return
    state['loading'] = True
    title.set_text('Loading playlists…')
    try:
        client = plex.PlexClient(plex_dal.get_token() or '')
        server = await asyncio.to_thread(client.server)
        playlists = await asyncio.to_thread(client.playlists, server)
    except (httpx.HTTPError, LookupError):
        ui.notify('Audera could not get the playlists from Plex.', type='negative', position='top-right')
        return
    finally:
        state['loading'] = False
        title.set_text(_playlist_title(state))

    chosen: dict = {'playlist': state['playlist']}
    rows: dict[str, ui.element] = {}

    def _select(p: Playlist) -> None:
        chosen['playlist'] = p
        for key, row in rows.items():
            row.props(f'aria-checked={"true" if key == p.key else "false"}')

    def _back() -> None:
        picker.set_visibility(False)
        form.set_visibility(True)

    def _on_choose() -> None:
        if chosen['playlist'] is not None:
            state['playlist'] = chosen['playlist']
            title.set_text(chosen['playlist'].title)
        _back()

    picker.clear()
    with picker:
        ui.label('Playlist').classes('font-medium text-lg')
        search = ui.input(placeholder='Search').props('dense').classes('w-full mt-[14px]').mark('playlist-search')
        with ui.column().classes('w-full gap-0 max-h-96 overflow-y-auto flex-nowrap'):
            for p in playlists:
                selected = state['playlist'] is not None and state['playlist'].key == p.key
                with ui.element('div').classes('audera-row w-full') as row:
                    ui.element('span').classes('audera-radio')
                    with ui.column().classes('gap-0 grow min-w-0'):
                        ui.label(p.title)
                        ui.label(f'{p.tracks:,} tracks · {_length(p.duration_ms)}').classes('text-sm text-gray-500')
                row.props(f'role=radio tabindex=0 aria-checked={"true" if selected else "false"}')
                row.on('click', lambda p=p: _select(p))
                row.on('keydown.enter', lambda p=p: _select(p))
                row.bind_visibility_from(search, 'value', lambda v, t=p.title: not v or v.lower() in t.lower())
                rows[p.key] = row.mark(f'playlist-{p.key}')
        with ui.row(wrap=False).classes('w-full justify-end items-center gap-[18px] mt-[18px]'):
            ui.button('Cancel', on_click=_back).props('flat dense')
            ui.button('Choose', on_click=_on_choose).props('dense').mark('playlist-choose')
    form.set_visibility(False)
    picker.set_visibility(True)


async def _on_connect_plex(page: 'Page', button: ui.button, link: ui.link) -> None:
    """Runs the Plex PIN sign-in, and keeps the account token for the playlists.

    Shows `link` to the sign-in page too, for a browser that blocks the new tab.
    """
    button.disable()
    try:
        pin_id, code = await asyncio.to_thread(plex.create_pin)
    except httpx.HTTPError:
        ui.notify('Audera could not reach Plex. Try again.', type='negative', position='top-right')
        button.enable()
        return
    auth_url = plex.auth_url(code)
    ui.navigate.to(auth_url, new_tab=True)
    link.props(f'href="{auth_url}"')
    link.set_visibility(True)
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
                notify_failure('Could not save the Plex token', exc)
                break
            page._build_automations_page.refresh()
            return
    if not button.is_deleted:
        button.enable()
