"""plex.tv HTTP API client: the PIN sign-in and the PlexAmp claim token.

Plain `httpx`, like `clients/plexamp.py`: a failed call raises `httpx.HTTPError`.
"""

import uuid
from importlib.metadata import version as _pkg_version
from typing import Optional

import httpx

import audera

CLIENT_ID = str(uuid.uuid4())
HEADERS = {
    'X-Plex-Product': audera.NAME,
    'X-Plex-Version': _pkg_version('audera'),
    'X-Plex-Client-Identifier': CLIENT_ID,
    'X-Plex-Platform': 'Linux',
    'Accept': 'application/json',
}


def create_pin() -> tuple[int, str]:
    """Creates a plex.tv sign-in PIN, and returns its id and its code."""
    resp = httpx.post(
        'https://plex.tv/api/v2/pins',
        params={'strong': 'true'},
        headers=HEADERS,
        timeout=10,
    )
    resp.raise_for_status()
    data = resp.json()
    return data['id'], data['code']


def poll_pin(pin_id: int) -> Optional[str]:
    """Returns the Plex account token after the user signs in, or `None` before."""
    resp = httpx.get(
        f'https://plex.tv/api/v2/pins/{pin_id}',
        headers=HEADERS,
        timeout=5,
    )
    resp.raise_for_status()
    return resp.json().get('authToken') or None


def get_claim_token(auth_token: str) -> str:
    """Returns a one-time token that claims PlexAmp for the Plex account."""
    resp = httpx.get(
        'https://plex.tv/api/claim/token.json',
        headers={**HEADERS, 'X-Plex-Token': auth_token},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()['token']
