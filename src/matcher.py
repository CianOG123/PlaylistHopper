"""Scores Tidal search candidates against a Spotify track."""
from dataclasses import dataclass
from typing import Optional

from rapidfuzz import fuzz

from .spotify_client import Track as SpotifyTrack


@dataclass
class Candidate:
    tidal_track: object  # tidalapi.Track
    score: float
    source: str  # "isrc" | "fuzzy" | "ai"


def _tidal_artist_str(t) -> str:
    try:
        return ", ".join(a.name for a in t.artists)
    except Exception:
        return getattr(getattr(t, "artist", None), "name", "")


def score_candidate(sp_track: SpotifyTrack, tidal_track) -> float:
    """0-100 similarity score combining title, artist, and duration."""
    title_score = fuzz.token_sort_ratio(sp_track.name.lower(), tidal_track.name.lower())
    artist_score = fuzz.token_sort_ratio(sp_track.artist_str.lower(), _tidal_artist_str(tidal_track).lower())

    sp_seconds = sp_track.duration_ms / 1000
    td_seconds = getattr(tidal_track, "duration", sp_seconds)
    duration_diff = abs(sp_seconds - td_seconds)
    # full marks within 2s, tapering to 0 by 15s off
    duration_score = max(0.0, 100 - (duration_diff / 15) * 100) if duration_diff <= 15 else 0.0

    # weighted blend — title and artist matter most, duration is a tiebreaker
    return title_score * 0.45 + artist_score * 0.4 + duration_score * 0.15


def best_fuzzy_match(sp_track: SpotifyTrack, candidates: list) -> Optional[Candidate]:
    if not candidates:
        return None
    scored = [Candidate(c, score_candidate(sp_track, c), "fuzzy") for c in candidates]
    scored.sort(key=lambda c: c.score, reverse=True)
    return scored[0]


def rank_candidates(sp_track: SpotifyTrack, candidates: list) -> list[Candidate]:
    scored = [Candidate(c, score_candidate(sp_track, c), "fuzzy") for c in candidates]
    scored.sort(key=lambda c: c.score, reverse=True)
    return scored
