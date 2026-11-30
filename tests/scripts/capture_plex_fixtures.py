"""
Captures real plex.tv and Plex Media Server responses and writes them as fixture files.

Usage:
    uv run python tests/scripts/capture_plex_fixtures.py

Reads the Plex account token from `PLEXAMP_TOKEN` in `.env`. Uses the first server in the
account's resources, and its own access token, which a shared server needs.

The script replaces each token with `REDACTED` and each IPv4 address with an address from
203.0.113.0/24, so the fixtures carry no secret and no home address.

Fixtures are written to tests/fixtures/plex/.
"""

import ipaddress
import json
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv

from audera.clients import plex

load_dotenv()

FIXTURES_DIR = Path(__file__).parent.parent / 'fixtures' / 'plex'
_IPV4 = re.compile(r'\b(\d{1,3})[.-](\d{1,3})[.-](\d{1,3})[.-](\d{1,3})\b')
_addresses: dict[str, int] = {}


def _scrub_text(text: str) -> str:
    def _replace(match: re.Match) -> str:
        sep = match.group(0)[len(match.group(1))]
        address = '.'.join(match.groups())
        try:
            ipaddress.IPv4Address(address)
        except ValueError:
            return match.group(0)
        n = _addresses.setdefault(address, len(_addresses) + 1)
        return sep.join(['203', '0', '113', str(n)])

    return _IPV4.sub(_replace, text)


def _scrub(value):
    if isinstance(value, dict):
        return {k: 'REDACTED' if 'token' in k.lower() and v else _scrub(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    if isinstance(value, str):
        return _scrub_text(value)
    return value


def _save(name: str, data) -> None:
    dest = FIXTURES_DIR / f'{name}.json'
    dest.write_text(json.dumps(_scrub(data), indent=2) + '\n')
    print(f'  saved -> {dest}')


def main():
    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
    token = os.environ['PLEXAMP_TOKEN']
    headers = {**plex.HEADERS, 'X-Plex-Token': token}
    resources = httpx.get(plex.RESOURCES_URL, params=plex.RESOURCES_PARAMS, headers=headers, timeout=15)
    resources.raise_for_status()
    _save('resources', resources.json())

    server = plex.PlexClient(token).server()
    playlists = httpx.get(
        f'{server.uri}/playlists',
        params={'playlistType': 'audio'},
        headers={**plex.HEADERS, 'X-Plex-Token': server.access_token},
        timeout=15,
    )
    playlists.raise_for_status()
    _save('playlists', playlists.json())

    # A play queue changes nothing that the user hears: it plays only when a player gets it.
    first = playlists.json()['MediaContainer']['Metadata'][0]
    queue = httpx.post(
        f'{server.uri}/playQueues',
        params={'type': 'audio', 'playlistID': first['ratingKey'], 'shuffle': '0', 'repeat': '0'},
        headers={**plex.HEADERS, 'X-Plex-Token': server.access_token},
        timeout=15,
    )
    queue.raise_for_status()
    _save('playqueue', queue.json())
    print('\nDone. Commit tests/fixtures/plex/ alongside test_plex.py.')


if __name__ == '__main__':
    main()
