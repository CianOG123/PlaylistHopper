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


def resolve_track(sp, td_session, sp_track, resolver, auto_accept_score, ai_fallback_min_score):
    """Returns (tidal_track_id, method) or (None, 'unresolved')."""
    # 1. ISRC exact match
    isrc_hits = tidal_client.search_by_isrc(td_session, sp_track.isrc)
    if isrc_hits:
        return isrc_hits[0].id, "isrc"

    # 2. Fuzzy search
    query = f"{sp_track.artist_str} {sp_track.name}"
    candidates = tidal_client.search_tracks(td_session, query, limit=5)
    ranked = rank_candidates(sp_track, candidates)

    if not ranked:
        return None, "unresolved"

    top = ranked[0]
    if top.score >= auto_accept_score:
        return top.tidal_track.id, "fuzzy"

    if top.score < ai_fallback_min_score:
        # too weak even to bother the AI with — straight to manual
        return _manual_resolve(sp_track, ranked)

    # 3. AI resolver on the ambiguous middle ground
    chosen = resolver.resolve(sp_track, ranked)
    if chosen:
        return chosen.tidal_track.id, "ai"

    return _manual_resolve(sp_track, ranked)


def _manual_resolve(sp_track, ranked):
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
    if choice is None or choice < 0 or choice >= len(ranked):
        return None, "unresolved"
    return ranked[choice].tidal_track.id, "manual"


@click.group()
def cli():
    pass


@cli.command()
@click.option("--dry-run", is_flag=True, help="Preview matches without creating anything on Tidal.")
@click.option("--playlist", default=None, help="Only migrate the playlist with this exact name.")
def migrate(dry_run, playlist):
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

    unresolved_rows = []

    for pl in playlists:
        console.print(f"\n[bold green]Playlist:[/bold green] {pl.name}")
        tracks = spotify_client.fetch_tracks(sp, pl.id)
        console.print(f"  {len(tracks)} tracks")

        resolved_ids = []
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("Matching", total=len(tracks))
            for t in tracks:
                tidal_id, method = resolve_track(
                    sp, td, t, resolver, config.AUTO_ACCEPT_SCORE, config.AI_FALLBACK_MIN_SCORE
                )
                if tidal_id:
                    resolved_ids.append(tidal_id)
                else:
                    unresolved_rows.append([pl.name, t.name, t.artist_str, t.album])
                progress.update(task, advance=1)

        console.print(f"  [green]{len(resolved_ids)} resolved[/green], "
                      f"[red]{len(tracks) - len(resolved_ids)} unresolved[/red]")

        if dry_run:
            continue

        tidal_playlist = tidal_client.get_or_create_playlist(td, pl.name)
        tidal_client.add_tracks(tidal_playlist, resolved_ids)
        console.print(f"  [bold]Created/updated Tidal playlist:[/bold] {pl.name}")

    if unresolved_rows:
        with open(config.UNRESOLVED_CSV, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["playlist", "track", "artist", "album"])
            writer.writerows(unresolved_rows)
        console.print(f"\n[yellow]{len(unresolved_rows)} unresolved tracks logged to {config.UNRESOLVED_CSV}[/yellow]")

    console.print("\n[bold cyan]Done.[/bold cyan]")


if __name__ == "__main__":
    cli()
