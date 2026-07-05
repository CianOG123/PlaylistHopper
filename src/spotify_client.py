"""Thin wrapper around spotipy for pulling playlists + tracks."""
from dataclasses import dataclass, field
from typing import Optional

import spotipy
from spotipy.oauth2 import SpotifyOAuth

from . import config

SCOPE = "playlist-read-private playlist-read-collaborative user-library-read"


@dataclass
class Track:
    name: str
    artists: list[str]
    album: str
    isrc: Optional[str]
    duration_ms: int
    spotify_id: str

    @property
    def artist_str(self) -> str:
        return ", ".join(self.artists)


@dataclass
class Playlist:
    id: str
    name: str
    tracks: list[Track] = field(default_factory=list)


def get_client() -> spotipy.Spotify:
    auth = SpotifyOAuth(
        client_id=config.SPOTIFY_CLIENT_ID,
        client_secret=config.SPOTIFY_CLIENT_SECRET,
        redirect_uri=config.SPOTIFY_REDIRECT_URI,
        scope=SCOPE,
        cache_path=f"{config.DATA_DIR}/.spotify_cache",
    )
    return spotipy.Spotify(auth_manager=auth)


def fetch_playlists(sp: spotipy.Spotify) -> list[Playlist]:
    """Fetch all of the current user's playlists (metadata only, no tracks yet)."""
    playlists = []
    results = sp.current_user_playlists(limit=50)
    while results:
        for item in results["items"]:
            if item is None:
                continue
            playlists.append(Playlist(id=item["id"], name=item["name"]))
        results = sp.next(results) if results.get("next") else None
    return playlists


def fetch_tracks(sp: spotipy.Spotify, playlist_id: str) -> list[Track]:
    """Fetch every track in a playlist, paginating as needed."""
    tracks = []
    results = sp.playlist_items(
        playlist_id,
        fields="items(item(id,name,duration_ms,external_ids,album(name),artists(name),type)),next",
        additional_types=["track"],
    )
    while results:
        for item in results["items"]:
            # Spotify's Feb 2026 Web API migration renamed this field from
            # "track" to "item" (and the field can represent a track,
            # episode, or audiobook chapter — hence the explicit type check).
            t = item.get("item")
            if not t or t.get("type") != "track" or not t.get("id"):
                continue  # skip local files / removed tracks / non-track items
            tracks.append(
                Track(
                    name=t["name"],
                    artists=[a["name"] for a in t["artists"]],
                    album=t["album"]["name"] if t.get("album") else "",
                    isrc=(t.get("external_ids") or {}).get("isrc"),
                    duration_ms=t["duration_ms"],
                    spotify_id=t["id"],
                )
            )
        results = sp.next(results) if results.get("next") else None
    return tracks
