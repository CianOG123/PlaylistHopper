"""Central config, loaded from .env"""
import os
from dotenv import load_dotenv

load_dotenv()


def _get(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


SPOTIFY_CLIENT_ID = _get("SPOTIFY_CLIENT_ID")
SPOTIFY_CLIENT_SECRET = _get("SPOTIFY_CLIENT_SECRET")
SPOTIFY_REDIRECT_URI = _get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")

AI_BACKEND = _get("AI_BACKEND", "claude").lower()  # claude | ollama | none

ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")
CLAUDE_MODEL = _get("CLAUDE_MODEL", "claude-haiku-4-5-20251001")

OLLAMA_HOST = _get("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL = _get("OLLAMA_MODEL", "qwen2.5:7b")

AUTO_ACCEPT_SCORE = float(_get("AUTO_ACCEPT_SCORE", "90"))
AI_FALLBACK_MIN_SCORE = float(_get("AI_FALLBACK_MIN_SCORE", "55"))

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
TIDAL_SESSION_FILE = os.path.join(DATA_DIR, "tidal_session.json")
UNRESOLVED_CSV = os.path.join(DATA_DIR, "unresolved.csv")

os.makedirs(DATA_DIR, exist_ok=True)
