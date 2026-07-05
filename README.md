# PlaylistHopper

Migrate your Spotify playlists to Tidal. Matches tracks by ISRC first (exact),
falls back to fuzzy title/artist matching, and uses an LLM to resolve
genuinely ambiguous cases (remixes, live versions, "feat." variants, typos).
Anything the LLM can't confidently resolve gets kicked to you in the CLI.

No paid third-party migration service required.

## How it works

1. Pull every playlist + track from your Spotify account (via the official API).
2. For each track, search Tidal:
   - Exact match on ISRC (International Standard Recording Code) — near-guaranteed correct.
   - Otherwise, fuzzy search on artist + title + duration.
3. If the fuzzy match is confident (score above threshold) → auto-accept.
4. If it's ambiguous → ask the AI resolver (Claude API or local Ollama) to pick
   the best candidate from the top search results, or say "no match."
5. If the AI can't resolve it either → you're prompted interactively in the CLI.
6. Creates the playlist in Tidal and adds all resolved tracks. Unresolved
   tracks are logged to `data/unresolved.csv` for manual follow-up.

## Setup

### 1. Install dependencies

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If activation fails with a "running scripts is disabled" error, run this once
first (only affects the current terminal session), then retry:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 2. Spotify credentials

Create an app at https://developer.spotify.com/dashboard (takes 2 minutes,
free). Set the redirect URI to `http://127.0.0.1:8888/callback`. Copy the
Client ID and Client Secret.

### 3. Configure

```powershell
Copy-Item .env.example .env
# then edit .env with your values
```

### 4. Tidal login

First run will open a device-login URL — visit it, enter the code, done.
The session is cached to `data/tidal_session.json` so you won't need to
re-auth every run.

### 5. AI backend (optional)

- **Claude API** (default): set `ANTHROPIC_API_KEY` in `.env`. Cheap — only
  called for ambiguous tracks, not every track.
- **Ollama** (free, local, no API key): install from https://ollama.com,
  run `ollama pull qwen2.5:7b`, set `AI_BACKEND=ollama` in `.env`. Slower
  (CPU inference), but private and free.
- **None**: set `AI_BACKEND=none` to skip AI entirely and resolve every
  ambiguous track interactively yourself.

## Usage

```powershell
python -m src.cli migrate                  # migrate everything
python -m src.cli migrate --dry-run        # preview matches, create nothing (recommend first)
python -m src.cli migrate --playlist "Gym" # migrate one playlist by name
```

## License

MIT — do whatever you want with it.
