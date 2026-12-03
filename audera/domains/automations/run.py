"""The steps of a run: start an automation, follow its fades, end it, and let a player leave it.

Each step is blocking and runs through the command queue. Audera saves the run before it changes
the players, so that a step after a restart can finish the start or undo the changes.

Snapserver calls raise `audera.errors.CommandError`. PlexAmp and Plex calls raise
`httpx.HTTPError`, and `PlexClient.server` raises `LookupError`.
"""

import datetime
import logging

import httpx

from audera.clients import PlexAmpClient, SnapserverClient
from audera.clients.plex import PlexClient
from audera.dal import automations as automations_dal
from audera.domains.automations import check_start, players_in_use, playing
from audera.domains.automations.timeline import due, ends_at, gain
from audera.domains.sources import attachable
from audera.domains.sources.catalog import PLEXAMP
from audera.errors import CommandError
from audera.models.automation import Automation, Run

logger = logging.getLogger(__name__)

# A Schedule starts only in this time after its start. Later, it does not play that day.
_START_WINDOW = datetime.timedelta(minutes=1)


def _save(a: Automation, run: Run | None) -> Automation:
    a = a.model_copy(update={'run': run})
    automations_dal.save(a)
    return a


def _record(a: Automation, now: datetime.datetime, snap: SnapserverClient, plexamp: PlexAmpClient) -> Run:
    """Saves the players' streams, the players to mute and unmute, the muted players and PlexAmp's volume, before any change."""
    streams = {group.id: group.stream_id for group in snap.get_groups()}
    clients = [c for c in snap.get_clients() if c.connected and c.group_id in streams]
    previous = {c.id: streams[c.group_id] for c in clients if c.id in a.player_ids}
    others = [c for c in clients if c.id not in a.player_ids and streams[c.group_id] == PLEXAMP]
    muted = [c.id for c in others if not c.muted]
    silent = [c.id for c in others if c.muted]
    # shortcut: covers the Mute switch only; a chosen player at volume 0 (CamillaDSP) stays silent. Add a CamillaDSP
    # client here if users hit it.
    unmuted = [c.id for c in clients if c.id in a.player_ids and c.muted]
    run = Run(
        started_at=now,
        previous_streams=previous,
        muted_ids=muted,
        silent_ids=silent,
        unmuted_ids=unmuted,
        previous_volume=plexamp.get_volume(),
    )
    _save(a, run)
    return run


def begin(
    a: Automation,
    now: datetime.datetime,
    snap: SnapserverClient,
    plexamp: PlexAmpClient,
    plex: PlexClient,
) -> Automation:
    """Starts a run of `a` that started at `now`, or finishes the start of a saved run.

    Moves the players into one group on PlexAmp, mutes the other PlexAmp players, and plays the
    playlist from volume 0. Returns `a` with its run.
    """
    run = a.run or _record(a, now, snap, plexamp)
    _gather(run, snap)
    for player_id in run.unmuted_ids:
        if player_id not in run.released_ids:
            snap.set_client_volume(player_id, 100, muted=False)
    for player_id in run.muted_ids:
        if player_id not in run.released_ids:
            snap.set_client_volume(player_id, 100, muted=True)
    plexamp.set_volume(0)
    server = plex.server()
    plexamp.play_playlist(server, plex.create_play_queue(server, a.playlist, a.shuffle))
    a = _save(a, run.model_copy(update={'state': 'playing'}))
    step(a, now, plexamp)
    return a


def _gather(run: Run, snap: SnapserverClient) -> None:
    """Moves the players that are still in the run into one group on PlexAmp."""
    groups = {c.id: c.group_id for c in snap.get_clients()}
    members = [player_id for player_id in run.previous_streams if player_id not in run.released_ids and player_id in groups]
    if members:
        group_id = groups[members[0]]
        snap.set_group_clients(group_id, members)
        snap.set_group_stream(group_id, PLEXAMP)


def _join_late(a: Automation, snap: SnapserverClient) -> Automation:
    """Adds each chosen player that connected after the start to the run. Returns `a` with its run.

    Audera saves the player's stream first, so that the end moves the player back to that stream.
    """
    run = a.run
    assert run is not None
    streams = {group.id: group.stream_id for group in snap.get_groups()}
    late = {
        c.id: streams[c.group_id]
        for c in snap.get_clients()
        if c.connected
        and c.group_id in streams
        and c.id in a.player_ids
        and c.id not in run.previous_streams
        and c.id not in run.released_ids
    }
    if not late:
        return a
    a = _save(a, run.model_copy(update={'previous_streams': {**run.previous_streams, **late}}))
    assert a.run is not None
    _gather(a.run, snap)
    return a


def step(a: Automation, now: datetime.datetime, plexamp: PlexAmpClient) -> None:
    """Sets PlexAmp's volume for `now`, on the fades."""
    assert a.run is not None
    plexamp.set_volume(round(a.volume * gain(a, a.run.started_at, now)))


def end(a: Automation, snap: SnapserverClient, plexamp: PlexAmpClient) -> None:
    """Ends the run of `a`, and clears it even when a step fails.

    Pauses PlexAmp, sets its volume back (or to the automation's volume, when PlexAmp gave none at
    the start), unmutes the other PlexAmp players, mutes again the chosen players that were muted, and moves each player
    that is still in the run back to its stream, when that stream runs.
    """
    run = a.run
    assert run is not None
    try:
        plexamp.pause()
        plexamp.set_volume(a.volume if run.previous_volume is None else run.previous_volume)
    except httpx.HTTPError as exc:
        logger.warning('%s ends, but PlexAmp did not answer: %s', a.name, exc)
    try:
        for player_id in run.muted_ids:
            if player_id not in run.released_ids:
                snap.set_client_volume(player_id, 100, muted=False)
        for player_id in run.unmuted_ids:
            if player_id not in run.released_ids:
                snap.set_client_volume(player_id, 100, muted=True)
        _move_back({k: v for k, v in run.previous_streams.items() if k not in run.released_ids}, snap)
    except CommandError as exc:
        logger.warning('%s ends, but Snapserver did not answer: %s', a.name, exc)
    _save(a, None)


def _move_back(previous_streams: dict[str, str], snap: SnapserverClient) -> None:
    """Gives each player its own group, and moves the group back to the player's stream when it runs."""
    clients = {c.id: c for c in snap.get_clients()}
    members = [player_id for player_id in previous_streams if player_id in clients]
    if not members:
        return
    # Snapserver moves each player that the group loses into a group of its own, on PlexAmp.
    snap.set_group_clients(clients[members[0]].group_id, members[:1])
    status = snap.get_stream_status()
    groups = {c.id: c.group_id for c in snap.get_clients()}
    for player_id in members:
        stream_id = previous_streams[player_id]
        if stream_id != PLEXAMP and attachable(stream_id, status):
            snap.set_group_stream(groups[player_id], stream_id)


def release(player_id: str, snap: SnapserverClient) -> None:
    """Lets `player_id` leave the run that uses it, before the user changes the player. Does nothing for a player not in use.

    Audera changes nothing else on the player: a muted player stays muted. A player that plays the run
    leaves the run's group and stays on PlexAmp, so that a move of its group does not move the run.
    """
    a = players_in_use(automations_dal.get_all()).get(player_id)
    if a is None or a.run is None:
        return
    run = a.run
    _save(a, run.model_copy(update={'released_ids': [*run.released_ids, player_id]}))
    others = [p for p in run.previous_streams if p != player_id and p not in run.released_ids]
    if player_id in run.previous_streams and others:
        groups = {c.id: c.group_id for c in snap.get_clients()}
        if player_id in groups:  # a player that Snapserver no longer lists has no group to leave
            snap.set_group_clients(groups[player_id], others)


def release_group(player_id: str, group_id: str, snap: SnapserverClient) -> str:
    """Lets each player in use in the group of `player_id` leave its run, before the user moves the group.

    A move takes the whole group, so each player in use in the group leaves its run. A player that plays a
    run leaves the run's group, so Audera reads the groups again. Returns the id of the group to move.
    """
    in_use = players_in_use(automations_dal.get_all())
    if not in_use:
        return group_id
    release(player_id, snap)
    groups = {c.id: c.group_id for c in snap.get_clients()}
    group_id = groups.get(player_id, group_id)
    for other in in_use:
        if other != player_id and groups.get(other) == group_id:
            release(other, snap)
    return group_id


def start(
    automation_id: str,
    now: datetime.datetime,
    snap: SnapserverClient,
    plexamp: PlexAmpClient,
    plex: PlexClient,
) -> None:
    """Starts the Manual automation `automation_id`, when the user taps Start. A second tap does nothing.

    Raises:
        ValueError: With the notice for the user, when another automation plays.
    """
    all_ = automations_dal.get_all()
    a = next(a for a in all_ if a.id == automation_id)
    if a.run is not None:
        return
    check_start(all_, a)
    try:
        begin(a, now, snap, plexamp, plex)
    except (CommandError, httpx.HTTPError, LookupError):
        a = next(a for a in automations_dal.get_all() if a.id == automation_id)
        if a.run is not None:
            end(a, snap, plexamp)  # undo the changes, so the user can tap Start again
        raise


def tick(now: datetime.datetime, snap: SnapserverClient, plexamp: PlexAmpClient, plex: PlexClient) -> None:
    """Does the steps that are due at `now`: ends, fades, then a Schedule start.

    A run ends when its time is over, or when the user turned its automation off. A Schedule starts
    only in the first minute after its start. A Schedule that comes due while another automation
    plays does not play that day, because there is one PlexAmp. A failed start puts the players back,
    and the next tick in that minute tries again.

    Raises:
        audera.errors.StorageError: When Audera cannot read the automations.
    """
    for a in automations_dal.get_all():
        if a.run is None:
            continue
        try:
            if not a.enabled or now >= ends_at(a, a.run.started_at):
                end(a, snap, plexamp)
            elif a.run.state == 'starting':
                begin(a, a.run.started_at, snap, plexamp, plex)
            else:
                step(_join_late(a, snap), now, plexamp)
        except (CommandError, httpx.HTTPError, LookupError) as exc:
            logger.warning('%s: a step of the run failed: %s', a.name, exc)

    all_ = automations_dal.get_all()
    for a in all_:
        started_at = due(a, now)
        if started_at is None or a.run is not None or now - started_at > _START_WINDOW:
            continue
        other = playing(all_)
        if other is not None:
            logger.debug('%s does not start, because %s plays', a.name, other.name)
            continue
        try:
            all_ = [begin(a, started_at, snap, plexamp, plex) if b.id == a.id else b for b in all_]
        except (CommandError, httpx.HTTPError, LookupError) as exc:
            logger.warning('%s did not start: %s', a.name, exc)
            a = next(b for b in automations_dal.get_all() if b.id == a.id)
            if a.run is not None:
                end(a, snap, plexamp)
            all_ = automations_dal.get_all()
