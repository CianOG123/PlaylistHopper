"""spotify2tidal CLI.

Usage:
    python -m src.cli migrate
    python -m src.cli migrate --dry-run
    python -m src.cli migrate --playlist "Gym"
"""
import csv

import click
from rich.console import Console
from rich.progress import Progress, BarColumn, TextColumn, TimeElapsedColumn
from rich.prompt import IntPrompt
from rich.table import Table

from . import config, spotify_client, tidal_client
from .ai_resolver import get_resolver
from .matcher import rank_candidates, _tidal_artist_str

console = Console()


def resolve_track(sp, td_session, sp_track, resolver, auto_accept_score, ai_fallback_min_score, progress=None):
    """Returns (tidal_track_id_or_None, method, ai_error_or_None)."""
    # 1. ISRC exact match
    isrc_hits = tidal_client.search_by_isrc(td_session, sp_track.isrc)
    if isrc_hits:
        return isrc_hits[0].id, "isrc", None

    # 2. Fuzzy search
    query = f"{sp_track.artist_str} {sp_track.name}"
    candidates = tidal_client.search_tracks(td_session, query, limit=5)
    ranked = rank_candidates(sp_track, candidates)

    if not ranked:
        return None, "unresolved", None

    top = ranked[0]
    if top.score >= auto_accept_score:
        return top.tidal_track.id, "fuzzy", None

    if top.score < ai_fallback_min_score:
        # too weak even to bother the AI with — straight to manual
        tidal_id, method = _manual_resolve(sp_track, ranked, progress)
        return tidal_id, method, None

    # 3. AI resolver on the ambiguous middle ground
    chosen = resolver.resolve(sp_track, ranked)
    ai_error = getattr(resolver, "last_error", None)
    if chosen:
        return chosen.tidal_track.id, "ai", None

    tidal_id, method = _manual_resolve(sp_track, ranked, progress)
    return tidal_id, method, ai_error


def _manual_resolve(sp_track, ranked, progress=None):
    # Pause the live progress bar while we print a table and wait on input —
    # otherwise its auto-refresh fights with the prompt and swallows keystrokes.
    if progress is not None:
        progress.stop()
    try:
        console.print(f"\n[yellow]Ambiguous:[/yellow] [bold]{sp_track.name}[/bold] — {sp_track.artist_str}")
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("#")
        table.add_column("Tidal Title")
        table.add_column("Artist")
        table.add_column("Score")
        for i, c in enumerate(ranked):
            table.add_row(str(i), c.tidal_track.name, _tidal_artist_str(c.tidal_track), f"{c.score:.0f}")
        table.add_row("s", "[dim]skip this track[/dim]", "", "")
        console.print(table)

        choice = IntPrompt.ask("Pick a track number, or -1 to skip", default=-1)
    finally:
        if progress is not None:
            progress.start()

    if choice is None or choice < 0 or choice >= len(ranked):
        return None, "unresolved"
    return ranked[choice].tidal_track.id, "manual"


@click.group()
def cli():
    pass


def _flush_unresolved(rows, csv_started):
    """Append rows to the unresolved CSV immediately, so a crash later in the
    run doesn't lose everything gathered so far. Returns the new csv_started
    state (True once the file has been created with a header)."""
    if not rows:
        return csv_started
    mode = "a" if csv_started else "w"
    with open(config.UNRESOLVED_CSV, mode, newline="") as f:
        writer = csv.writer(f)
        if not csv_started:
            writer.writerow(["playlist", "track", "artist", "album"])
        writer.writerows(rows)
    return True


@cli.command()
@click.option("--dry-run", is_flag=True, help="Preview matches without creating anything on Tidal.")
@click.option("--playlist", default=None, help="Only migrate the playlist with this exact name.")
@click.option("--start-after", default=None,
              help="Resume a previous run: skip playlists up through this exact name "
                   "(in fetch order), then process only what comes after it.")
def migrate(dry_run, playlist, start_after):
    console.print("[bold cyan]spotify2tidal[/bold cyan]\n")

    console.print("Logging in to Spotify...")
    sp = spotify_client.get_client()

    console.print("Logging in to Tidal (check terminal for a login URL on first run)...")
    td = tidal_client.get_session()

    resolver = get_resolver()
    console.print(f"AI backend: [bold]{config.AI_BACKEND}[/bold]\n")

    playlists = spotify_client.fetch_playlists(sp)
    if playlist:
        playlists = [p for p in playlists if p.name == playlist]
        if not playlists:
            console.print(f"[red]No Spotify playlist found named '{playlist}'[/red]")
            return
    elif start_after:
        names = [p.name for p in playlists]
        if start_after not in names:
            console.print(f"[red]No playlist named '{start_after}' found to resume after[/red]")
            return
        idx = names.index(start_after)
        console.print(f"[dim]Resuming after '{start_after}' — skipping {idx + 1} already-processed playlist(s)[/dim]\n")
        playlists = playlists[idx + 1:]

    total_unresolved = 0
    csv_started = False
    failed_playlists = []

    for pl in playlists:
        console.print(f"\n[bold green]Playlist:[/bold green] {pl.name}")

        try:
            tracks = spotify_client.fetch_tracks(sp, pl.id)
            console.print(f"  {len(tracks)} tracks")

            resolved_ids = []
            playlist_unresolved = []
            ai_failures = []
            with Progress(
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TextColumn("{task.completed}/{task.total}"),
                TimeElapsedColumn(),
                console=console,
            ) as progress:
                task = progress.add_task("Matching", total=len(tracks))
                for t in tracks:
                    tidal_id, method, ai_error = resolve_track(
                        sp, td, t, resolver, config.AUTO_ACCEPT_SCORE, config.AI_FALLBACK_MIN_SCORE, progress
                    )
                    if ai_error:
                        ai_failures.append((t.name, t.artist_str, ai_error))
                    if tidal_id:
                        resolved_ids.append(tidal_id)
                    else:
                        playlist_unresolved.append([pl.name, t.name, t.artist_str, t.album])
                    progress.update(task, advance=1)

            console.print(f"  [green]{len(resolved_ids)} resolved[/green], "
                          f"[red]{len(playlist_unresolved)} unresolved[/red]")

            if ai_failures:
                console.print(f"  [magenta]{len(ai_failures)} AI resolver call(s) failed, fell back to manual:[/magenta]")
                for name, artist, err in ai_failures[:5]:
                    console.print(f"    - {name} — {artist}: {err}")
                if len(ai_failures) > 5:
                    console.print(f"    ... and {len(ai_failures) - 5} more")

            csv_started = _flush_unresolved(playlist_unresolved, csv_started)
            total_unresolved += len(playlist_unresolved)

            if dry_run:
                continue

            tidal_playlist = tidal_client.get_or_create_playlist(td, pl.name)
            tidal_client.add_tracks(tidal_playlist, resolved_ids)
            console.print(f"  [bold]Created/updated Tidal playlist:[/bold] {pl.name}")

        except Exception as e:
            failed_playlists.append((pl.name, f"{type(e).__name__}: {e}"))
            console.print(f"  [bold red]Failed to process this playlist, skipping:[/bold red] {type(e).__name__}: {e}")
            continue

    if total_unresolved:
        console.print(f"\n[yellow]{total_unresolved} unresolved tracks logged to {config.UNRESOLVED_CSV}[/yellow]")

    if failed_playlists:
        console.print(f"\n[bold red]{len(failed_playlists)} playlist(s) failed entirely and were skipped "
                      f"(the rest of the run still completed normally):[/bold red]")
        for name, err in failed_playlists:
            console.print(f"  - {name}: {err}")
        console.print("[dim]Retry an individual one later with --playlist \"<name>\"[/dim]")

    console.print("\n[bold cyan]Done.[/bold cyan]")


if __name__ == "__main__":
    cli()
