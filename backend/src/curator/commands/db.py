# ruff: noqa: F403,F405
# mypy: disable-error-code=name-defined
"""Db commands for the `wiki` CLI."""

from __future__ import annotations

from .common import *

db_app = typer.Typer(
    name="db",
    help="Cross-device knowledge synchronization via JSONL export and import.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)

@db_app.command("export")
def db_export(
    out: Optional[Path] = typer.Option(
        None,
        "--out",
        "-o",
        help="Output .jsonl file path. Defaults to .curator/export-YYYYMMDD.jsonl.",
    ),
    since: Optional[str] = typer.Option(
        None,
        "--since",
        help="Only export rows updated at or after this ISO datetime.",
    ),
    compress: bool = typer.Option(False, "--compress", help="Write gzip-compressed .jsonl.gz output."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable JSON summary.", hidden=True),
) -> None:
    """Export the knowledge DB to a JSONL file for cross-device transfer."""
    import datetime as _dt
    from curator.db_sync import export_knowledge

    paths = _resolve_root_or_die()
    if out is None:
        date_str = _dt.date.today().strftime("%Y%m%d")
        out = paths.internal / f"export-{date_str}.jsonl"
        if compress:
            out = out.with_suffix(".jsonl.gz")

    stats = export_knowledge(paths.state_db, out, since=since, compress=compress)

    if json_output:
        _print_json({"out": str(out), "total_rows": stats.total_rows, "by_table": stats.rows_by_table})
    else:
        console.print(f"[green]Exported {stats.total_rows} rows → {out}[/green]")
        for tbl, count in stats.rows_by_table.items():
            if count:
                console.print(f"  {tbl}: {count}")


@db_app.command("import")
def db_import(
    path: Path = typer.Argument(..., help="Path to .jsonl or .jsonl.gz export file."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview changes without writing to DB."),
    skip_reindex: bool = typer.Option(False, "--skip-reindex", help="Skip automatic wiki reindex after import."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable JSON summary.", hidden=True),
) -> None:
    """Import a JSONL export file into the local knowledge DB (LWW merge)."""
    from curator.db_sync import import_knowledge

    if not path.exists():
        console.print(f"[red]File not found: {path}[/red]")
        raise typer.Exit(1)

    paths = _resolve_root_or_die()
    try:
        stats = import_knowledge(paths.state_db, path, dry_run=dry_run)
    except ValueError as e:
        console.print(f"[red]Import failed: {e}[/red]")
        raise typer.Exit(1)

    summary = {
        "dry_run": dry_run,
        "inserted": stats.inserted,
        "updated": stats.updated,
        "skipped": stats.skipped,
        "deleted": stats.deleted,
        "rejected": stats.rejected,
        "remapped": stats.remapped,
        "provenance_dropped": stats.provenance_dropped,
        "missing_prompt_references": stats.missing_prompt_references,
    }

    if json_output:
        _print_json(summary)
    else:
        tag = "[dim](dry-run)[/dim] " if dry_run else ""
        console.print(
            f"[green]{tag}Import complete:[/green] "
            f"+{stats.inserted} inserted, ~{stats.updated} updated, "
            f"{stats.skipped} skipped, {stats.deleted} deleted"
            + (
                f", [red]{stats.rejected} rejected[/red]"
                if stats.rejected
                else ""
            )
        )
        if stats.provenance_dropped:
            console.print(
                f"[yellow]{stats.provenance_dropped} source reference(s) could not "
                "be resolved locally.[/yellow] Original provenance remains recorded."
            )
        if stats.missing_prompt_references:
            console.print(
                f"[yellow]{stats.missing_prompt_references} existing reference(s) "
                "still lack prompt diagnostics.[/yellow] Recover an intact peer export."
            )
        if stats.remapped:
            # Say it rather than repair in silence. A non-zero count means the
            # two devices had independently extracted the same entity or span
            # and minted different ids for it -- normal, not an error, but the
            # user should be able to see that their two vaults are converging.
            console.print(
                f"[dim]{stats.remapped} reference(s) re-pointed at rows this "
                f"device already had under a different id.[/dim]"
            )
        if stats.rejected:
            console.print(
                f"[yellow]{stats.rejected} row(s) were refused by the database "
                f"and are NOT in this vault.[/yellow] The peer export is likely "
                f"truncated or malformed; re-export from that device."
            )

    if not dry_run and not skip_reindex:
        console.print("[dim]Running wiki reindex…[/dim]")
        _refresh_search_index(paths)


@db_app.command("autosync")
def db_autosync(
    dry_run: bool = typer.Option(False, "--dry-run", help="Preview without writing to DB or sync files."),
    skip_reindex: bool = typer.Option(False, "--skip-reindex", help="Skip wiki reindex after import."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable JSON summary.", hidden=True),
) -> None:
    """Bidirectional cross-device sync: import peers (+ merge conflict files), then
    export this device's snapshot if anything changed (one-writer-per-file)."""
    from curator.db_sync import SyncError, autosync

    paths = _resolve_root_or_die()
    try:
        res = autosync(paths.internal, paths.state_db, dry_run=dry_run)
    except SyncError as exc:
        if json_output:
            _print_json({"ok": False, "error": str(exc)})
        else:
            console.print(f"[red]Auto-sync failed:[/red] {exc}")
        raise typer.Exit(code=1) from exc

    total = sum(
        s.inserted + s.updated + s.deleted for s in res.imported.values()
    )
    summary = {
        "dry_run": res.dry_run,
        "imported_files": len(res.imported),
        "inserted": sum(s.inserted for s in res.imported.values()),
        "rejected": sum(s.rejected for s in res.imported.values()),
        "remapped": sum(s.remapped for s in res.imported.values()),
        "provenance_dropped": sum(
            s.provenance_dropped for s in res.imported.values()
        ),
        "missing_prompt_references": next(
            (s.missing_prompt_references for s in reversed(res.imported.values())), 0
        ),
        "updated": sum(s.updated for s in res.imported.values()),
        "deleted": sum(s.deleted for s in res.imported.values()),
        "conflicts": res.conflicts,
        "exported": res.exported,
        "would_export": res.would_export,
    }

    if json_output:
        _print_json(summary)
    else:
        tag = "[dim](dry-run)[/dim] " if dry_run else ""
        console.print(
            f"[green]{tag}Auto-sync:[/green] "
            f"+{summary['inserted']} inserted, ~{summary['updated']} updated, "
            f"{summary['deleted']} deleted from {summary['imported_files']} peer file(s)"
            + (
                f", [red]{summary['rejected']} rejected[/red]"
                if summary["rejected"]
                else ""
            )
        )
        if summary["provenance_dropped"]:
            console.print(
                f"[yellow]{summary['provenance_dropped']} source reference(s) "
                "could not be resolved locally.[/yellow] Original provenance remains recorded."
            )
        if summary["missing_prompt_references"]:
            console.print(
                f"[yellow]{summary['missing_prompt_references']} existing reference(s) "
                "still lack prompt diagnostics.[/yellow] Recover an intact peer export."
            )
        if summary["remapped"]:
            # Same reasoning as `rejected` below, and the same omission it was
            # once fixed for: autosync is the hands-off path, so anything worth
            # telling the user in `wiki db import` is worth telling them here.
            console.print(
                f"[dim]{summary['remapped']} reference(s) re-pointed at rows this "
                f"device already had under a different id.[/dim]"
            )
        if summary["rejected"]:
            # autosync is the hands-off default, so a silent loss here is the
            # one this feature exists to prevent. Never let it print green only.
            console.print(
                f"[yellow]{summary['rejected']} row(s) were refused by the "
                f"database and are NOT in this vault.[/yellow] A peer export is "
                f"likely truncated or malformed; re-export from that device."
            )
        if res.conflicts:
            console.print(f"[yellow]Merged {len(res.conflicts)} Syncthing conflict file(s).[/yellow]")
        if res.exported:
            console.print(f"[dim]Exported snapshot → {res.exported}[/dim]")
        elif dry_run and res.would_export:
            console.print(
                "[yellow]Export pending:[/yellow] local knowledge is newer than "
                "this device's snapshot — a real run would export."
            )

    if not dry_run and not skip_reindex and total:
        console.print("[dim]Running wiki reindex…[/dim]")
        _refresh_search_index(paths)


@db_app.command("migrate")
def db_migrate(
    backup_dir: Path = typer.Option(..., "--backup-dir", help="New private directory outside the vault."),
    apply: bool = typer.Option(False, "--apply", help="Adopt schema 15 after backing up. Default rehearses on a copy."),
    json_output: bool = typer.Option(False, "--json", help="Emit migration counts and backup path."),
) -> None:
    """Back up a schema 14 database and rehearse or apply schema 15 adoption."""
    import sqlite3

    from curator.prompt_migration import migrate

    try:
        result = migrate(_resolve_root_or_die(), backup_dir, apply=apply)
    except (ValueError, OSError, sqlite3.Error) as exc:
        if json_output:
            _print_json({"error": str(exc)})
        else:
            console.print(f"[red]Migration refused[/red] {exc}")
        raise typer.Exit(1) from exc
    if json_output:
        _print_json(result)
    else:
        console.print("Schema 15 applied" if apply else "Rehearsal complete. Original database unchanged.")
        console.print(result)
