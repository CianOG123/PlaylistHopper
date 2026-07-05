"""Thin wrapper around tidalapi (EbbLabs/python-tidal fork).

Install with: pip install tidalapi
"""
import pathlib
from typing import Optional

import tidalapi

from . import config


def get_session() -> tidalapi.Session:
    """Log in to Tidal, reusing a cached session file if present.

    First run opens a device-login URL in the terminal: visit it, enter the
    code shown, and the session gets cached for next time.
    """
    session = tidalapi.Session()
    session_file = pathlib.Path(config.TIDAL_SESSION_FILE)

    # login_session_file handles load + refresh + fallback to interactive
    # device-code login automatically, and (re)writes the file as needed.
    session.login_session_file(session_file)

    if not session.check_login():
        raise RuntimeError("Tidal login failed — delete data/tidal_session.json and retry.")

    return session


def search_by_isrc(session: tidalapi.Session, isrc: str) -> list[tidalapi.Track]:
    """Attempt an ISRC lookup. Falls back to empty list if unsupported."""
    if not isrc:
        return []
    try:
        # Not all tidalapi versions expose a dedicated ISRC filter; this hits
        # the raw API endpoint directly. If it fails, we just fall back to
        # fuzzy search — no big deal.
        resp = session.request.request(
            "GET", "tracks", params={"filter[isrc]": isrc, "countryCode": session.country_code}
        )
        data = resp.json() if hasattr(resp, "json") else {}
        items = data.get("data", [])
        results = []
        for item in items:
            try:
                track_id = int(item["id"])
                results.append(session.track(track_id))
            except Exception:
                continue
        return results
    except Exception:
        return []


def search_tracks(session: tidalapi.Session, query: str, limit: int = 5) -> list[tidalapi.Track]:
    """Fuzzy search Tidal for a track by free-text query (e.g. 'artist title')."""
    try:
        results = session.search(query, models=[tidalapi.media.Track], limit=limit)
        return results.get("tracks", [])[:limit]
    except Exception:
        return []


def get_or_create_playlist(session: tidalapi.Session, name: str, description: str = ""):
    user = session.user
    existing = {p.name: p for p in user.playlists()}
    if name in existing:
        return existing[name]
    return user.create_playlist(name, description)


def add_tracks(playlist, track_ids: list[int]) -> None:
    if track_ids:
        playlist.add(track_ids)
