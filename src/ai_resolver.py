"""Pluggable AI backend for resolving ambiguous track matches.

Only called when fuzzy matching can't confidently pick a candidate — e.g.
remixes, live versions, "feat." formatting differences, typos. Given the
Spotify track and a handful of Tidal candidates, the model either picks one
or says none of them are right.
"""
import json
from abc import ABC, abstractmethod
from typing import Optional

import requests

from . import config
from .matcher import Candidate, _tidal_artist_str
from .spotify_client import Track as SpotifyTrack


def _parse_json_response(text: str) -> dict:
    """Models sometimes wrap the JSON in a markdown code fence even when told
    not to. Strip that before parsing so it doesn't look like a hard failure.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    return json.loads(text)


def _build_prompt(sp_track: SpotifyTrack, candidates: list[Candidate]) -> str:
    options = "\n".join(
        f"{i}. \"{c.tidal_track.name}\" by {_tidal_artist_str(c.tidal_track)} "
        f"({getattr(c.tidal_track, 'duration', '?')}s)"
        for i, c in enumerate(candidates)
    )
    return (
        "I'm migrating a playlist from Spotify to Tidal. Here is the source track:\n\n"
        f'"{sp_track.name}" by {sp_track.artist_str} ({sp_track.duration_ms // 1000}s), '
        f"album: {sp_track.album}\n\n"
        "Here are the Tidal search candidates:\n\n"
        f"{options}\n\n"
        "Which candidate (by number) is the correct match for the same recording? "
        "Minor formatting differences, remaster tags, or 'feat.' variations still "
        "count as a match if it's the same song. A different version, remix, live "
        "recording, or cover does NOT count as a match unless the Spotify track "
        "itself is that version.\n\n"
        'Respond with ONLY a JSON object: {"index": <int or null>, "reason": "<short reason>"}. '
        "Use null if none of the candidates are correct."
    )


class Resolver(ABC):
    @abstractmethod
    def resolve(self, sp_track: SpotifyTrack, candidates: list[Candidate]) -> Optional[Candidate]:
        """Return the chosen Candidate, or None if no confident match."""


class NullResolver(Resolver):
    """No AI — always defers to the caller (interactive CLI prompt)."""

    def resolve(self, sp_track, candidates):
        return None


class ClaudeResolver(Resolver):
    def __init__(self):
        import anthropic

        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.last_error: Optional[str] = None

    def resolve(self, sp_track: SpotifyTrack, candidates: list[Candidate]) -> Optional[Candidate]:
        self.last_error = None
        if not candidates:
            return None
        prompt = _build_prompt(sp_track, candidates)
        try:
            resp = self.client.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            text = resp.content[0].text
            parsed = _parse_json_response(text)
            idx = parsed.get("index")
            if idx is None:
                return None
            chosen = candidates[int(idx)]
            chosen.source = "ai"
            return chosen
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return None


class OllamaResolver(Resolver):
    def __init__(self):
        self.host = config.OLLAMA_HOST
        self.model = config.OLLAMA_MODEL
        self.last_error: Optional[str] = None

    def resolve(self, sp_track: SpotifyTrack, candidates: list[Candidate]) -> Optional[Candidate]:
        self.last_error = None
        if not candidates:
            return None
        prompt = _build_prompt(sp_track, candidates)
        try:
            resp = requests.post(
                f"{self.host}/api/generate",
                json={"model": self.model, "prompt": prompt, "stream": False, "format": "json"},
                timeout=60,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "{}")
            parsed = _parse_json_response(text)
            idx = parsed.get("index")
            if idx is None:
                return None
            chosen = candidates[int(idx)]
            chosen.source = "ai"
            return chosen
        except Exception as e:
            self.last_error = f"{type(e).__name__}: {e}"
            return None


def get_resolver() -> Resolver:
    backend = config.AI_BACKEND
    if backend == "claude":
        return ClaudeResolver()
    if backend == "ollama":
        return OllamaResolver()
    return NullResolver()
