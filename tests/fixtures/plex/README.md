# tests/fixtures/plex

Fixtures captured from plex.tv and a real Plex Media Server that is shared with the Plex account. **Never hand-write these files.**

## Regenerating

Requires `PLEXAMP_TOKEN` (a Plex account token) in `.env`. Then:

```bash
uv run python tests/scripts/capture_plex_fixtures.py
```

The script replaces each token with `REDACTED` and each IPv4 address with an address from `203.0.113.0/24`, in the same way in each file.

| File | Captured from |
|---|---|
| `resources.json` | `GET https://plex.tv/api/v2/resources`: the account's servers and players, with their connections |
| `playlists.json` | `GET {server}/playlists?playlistType=audio`, with the server's own access token |
| `playqueue.json` | `POST {server}/playQueues?type=audio&playlistID=…` for the first playlist. A play queue plays only when a player gets it, so the capture plays nothing. |
