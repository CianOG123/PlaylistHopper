# Project handoff: spotify2tidal

## What this is

A CLI tool that migrates Spotify playlists to Tidal without paying for a
third-party migration service. Matches tracks by ISRC (exact) first, falls
back to fuzzy artist/title/duration matching, and uses a pluggable AI
resolver (Claude, local Ollama, or none) to adjudicate ambiguous cases.
Anything unresolved gets an interactive prompt or is logged to CSV.

Built to be posted publicly on GitHub and linked from a LinkedIn post about
digital service pricing in Ireland and staying flexible with subscriptions
rather than getting locked in.

## Repo name

Not yet finalized — candidate names discussed: `churn-baby-churn`,
`loyalty-is-a-liability`, `SpoTidal`, `svc-hop`, `SubscriptionFluid`,
`PriceHikeExit`, `the-unbundling`. Confirm the chosen name with the repo
owner before creating the repo, and update the `README.md` title/references
and this file if it differs from what's currently in the README.

## License

MIT — file included at `LICENSE`. Chosen deliberately for zero-friction
reuse (no copyleft obligations), matching the "share this freely" spirit of
the project.

## Setup task for this repo

1. Create a new **public** GitHub repository under the owner's account.
2. Push this project as-is, preserving the directory structure below.
3. Confirm `.env` is NOT committed (it's already in `.gitignore`, along with
   `data/tidal_session.json` and `data/unresolved.csv` — these contain
   credentials/session tokens and must never be pushed).
4. `data/.gitkeep` exists just to keep the empty `data/` directory tracked
   in git — keep it.
5. Set the repo description to something short, e.g. "Migrate Spotify
   playlists to Tidal — free, open source, no paid migration service
   needed."
6. Add topics/tags: `spotify`, `tidal`, `playlist-migration`,
   `python`, `cli`, `claude-api`, `open-source`.
7. Leave README.md as the repo's main documentation (already written, no
   changes needed unless the repo name changes — see above).

## Project structure

```
spotify2tidal/
├── LICENSE                  # MIT
├── README.md                # Full setup + usage docs
├── requirements.txt         # pip dependencies
├── .env.example             # Config template (copy to .env, fill in, never commit .env)
├── .gitignore
├── data/
│   └── .gitkeep             # keeps dir tracked; tidal_session.json and unresolved.csv land here at runtime
└── src/
    ├── __init__.py
    ├── config.py             # loads .env, exposes all settings
    ├── spotify_client.py     # spotipy wrapper: fetch playlists + tracks (incl. ISRC)
    ├── tidal_client.py       # tidalapi wrapper: device-flow login, ISRC lookup, search, playlist write
    ├── matcher.py            # rapidfuzz scoring of Tidal candidates vs. Spotify track
    ├── ai_resolver.py        # pluggable resolver: ClaudeResolver / OllamaResolver / NullResolver
    └── cli.py                # click + rich CLI entrypoint, ties it all together
```

## How the matching pipeline works (for context, not action needed)

1. Try exact match via ISRC (International Standard Recording Code).
2. If no ISRC hit, fuzzy-search Tidal on "artist + title" and score
   candidates on title similarity, artist similarity, and duration.
3. Score above `AUTO_ACCEPT_SCORE` (default 90) → auto-accept.
4. Score in the ambiguous middle band → ask the configured AI resolver to
   pick the best candidate or say none match.
5. If AI is disabled (`AI_BACKEND=none`) or declines to pick → interactive
   terminal prompt showing ranked candidates for the user to choose from.
6. Anything still unresolved is logged to `data/unresolved.csv`.

## Known caveat worth flagging in the repo (e.g. as a GitHub issue)

The ISRC lookup in `tidal_client.py` hits a raw Tidal API endpoint since the
`tidalapi` Python library doesn't expose a first-class ISRC filter method.
It's wrapped in a try/except so it fails gracefully to fuzzy matching if
Tidal's API shape differs from what's assumed — but it hasn't been verified
against a live account yet. Worth opening a "help wanted / needs testing"
issue for this once the repo is live.
