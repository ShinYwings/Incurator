# ruff: noqa: F403,F405
# mypy: disable-error-code=name-defined
"""Gc commands for the `wiki` CLI."""

from __future__ import annotations

from .common import *

gc_app = typer.Typer(
    name="gc",
    help="Reclaim disk safely, apply the retention you have opted into, and report what grows but must be kept.",
    no_args_is_help=True,
    add_completion=False,
    rich_markup_mode="rich",
)


def _repo_cache_root() -> Path:
    """The `.cache/` that holds the per-vault namespaces.

    `get_vault_cache_dir` builds `<cache>/vaults/<key>`, so its parent's parent
    is the root the sweep walks. Derived from the same function rather than
    rebuilt, so the two cannot drift apart.
    """
    from .. import config as _cfg

    return _cfg.get_vault_cache_dir(Path("/nonexistent")).parent.parent


def _build() -> tuple[Any, Any, dict]:
    from .. import config as _cfg
    from .. import gc as gc_mod

    paths = _resolve_root_or_die()
    config = _cfg.load_config(paths)
    return paths, gc_mod.build_plan(paths, _repo_cache_root()), config


@gc_app.command("plan")
def gc_plan(
    json_output: bool = typer.Option(False, "--json", help="Machine-readable JSON summary.", hidden=True),
) -> None:
    """Show what would be reclaimed — and what grows but is deliberately kept."""
    from .. import gc as gc_mod

    from ..session_evidence import terminal_receipt_bytes
    paths, plan, config = _build()
    receipt_bytes = terminal_receipt_bytes(paths.root)
    sessions_n, sessions_bytes = gc_mod.plan_session_prune(paths, config)
    runs_keep = gc_mod.prompt_runs_keep(config)
    runs_n = gc_mod.plan_prompt_run_cap(paths.state_db, runs_keep)
    if json_output:
        _print_json({
            "sessions_prunable": sessions_n,
            "deleted_receipt_bytes": receipt_bytes,
            "prompt_runs_prunable": runs_n,
            "reclaimable": [
                {"path": str(i.path), "bytes": i.bytes, "reason": i.reason}
                for i in plan.reclaimable
            ],
            "bytes_reclaimable": plan.bytes_reclaimable,
            "retained": [
                {"label": r.label, "amount": r.amount, "reason": r.reason}
                for r in plan.retained
            ],
        })
        return

    if receipt_bytes:
        console.print(f"Deleted chat receipts eligible for cleanup: {receipt_bytes:,} bytes")
    if plan.reclaimable:
        console.print(
            f"[bold]Reclaimable[/bold] — {len(plan.reclaimable)} item(s), "
            f"{gc_mod._human(plan.bytes_reclaimable)}"
        )
        for item in plan.reclaimable:
            console.print(f"  {gc_mod._human(item.bytes):>9}  {item.path.name}  [dim]{item.reason}[/dim]")
        console.print("\nRun [bold]wiki gc run[/bold] to remove them.")
    elif not receipt_bytes and not sessions_n and not runs_n:
        _ok("Nothing to reclaim.")

    days = gc_mod._session_retention_days(config)
    if sessions_bytes:
        console.print("\n[bold]Chat history[/bold]")
        if sessions_n < 0:
            # -1 means the store could not be parsed. Printing "0 past the
            # window" here would report a corrupt file as healthy.
            _warn(
                f".curator/sessions.json — {gc_mod._human(sessions_bytes)}, "
                f"UNREADABLE. Retention cannot run and `wiki gc run` will leave "
                f"it untouched rather than overwrite what it cannot parse."
            )
        elif days <= 0:
            console.print(
                f"  [cyan].curator/sessions.json[/cyan] — {gc_mod._human(sessions_bytes)}, "
                f"retention [bold]off[/bold] (nothing is ever removed)"
            )
            console.print(
                "    [dim]Set a window with `wiki config set gc.sessions_retention_days 90` "
                "(30/90/180/365). Chats are your own writing, so the default keeps them "
                "forever. A window removes them on EVERY device, not just this one.[/dim]"
            )
        else:
            console.print(
                f"  [cyan].curator/sessions.json[/cyan] — {gc_mod._human(sessions_bytes)}, "
                f"keeping {days} days; [bold]{sessions_n}[/bold] session(s) past the window"
            )

    console.print("\n[bold]LLM call log[/bold]")
    total_runs = gc_mod._row_count(paths.state_db, "prompt_runs")
    if runs_keep <= 0:
        console.print(
            f"  [cyan]prompt_runs[/cyan] — {total_runs:,} rows, cap [bold]off[/bold]"
        )
        console.print(
            "    [dim]Set one with `wiki config set gc.prompt_runs_keep 1000`. Runs "
            "still referenced by a report, unit, entity or relation are ALWAYS kept — "
            "deleting one would silently re-bill a finished L3 report. Removal "
            "applies to every device you sync with.[/dim]"
        )
    else:
        console.print(
            f"  [cyan]prompt_runs[/cyan] — {total_runs:,} rows, keeping {runs_keep:,} "
            f"unreferenced; [bold]{runs_n:,}[/bold] over the cap"
        )

    if plan.retained:
        console.print("\n[bold]Grows, and deliberately kept[/bold]")
        for r in plan.retained:
            console.print(f"  [cyan]{r.label}[/cyan] — {r.amount}")
            console.print(f"    [dim]{r.reason}[/dim]")


@gc_app.command("run")
def gc_run(
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable JSON summary.", hidden=True),
) -> None:
    """Delete the reclaimable items and apply any retention you have opted into.

    Synced data is never touched by DEFAULT — the chat window and the
    `prompt_runs` cap are both off until set — but when either is configured this
    command does delete synced rows, and says so before acting. An earlier
    version of this docstring claimed "nothing synced is ever touched", which
    stopped being true the moment the cap shipped.
    """
    from .. import gc as gc_mod

    from ..session_evidence import terminal_receipt_bytes
    paths, plan, config = _build()
    receipt_bytes = terminal_receipt_bytes(paths.root)
    sessions_n, _bytes = gc_mod.plan_session_prune(paths, config)
    keep = gc_mod.prompt_runs_keep(config)
    runs_n = gc_mod.plan_prompt_run_cap(paths.state_db, keep)
    # Preview treats all pins as live. A dead process can therefore be the
    # only reason there is anything to reclaim, even with a zero preview.
    check_pins = keep > 0 and gc_mod._row_count(paths.state_db, "prompt_run_owners") > 0
    if not plan.reclaimable and not sessions_n and not runs_n and not check_pins and not receipt_bytes:
        if json_output:
            _print_json({"removed": 0, "bytes_freed": 0})
        else:
            _ok("Nothing to reclaim.")
        return

    if not yes and not json_output:
        if plan.reclaimable:
            console.print(
                f"About to delete {len(plan.reclaimable)} cache director(ies), "
                f"{gc_mod._human(plan.bytes_reclaimable)}:"
            )
            for item in plan.reclaimable:
                console.print(f"  {item.path}  [dim]{item.reason}[/dim]")
        if sessions_n:
            _warn(
                f"{sessions_n} chat session(s) are past your retention window. "
                f"Removing them takes effect on EVERY device you sync with, not "
                f"just this one, and cannot be undone."
            )
        if receipt_bytes:
            _warn(f"Reclaim {receipt_bytes:,} bytes of receipts from deleted chats.")
        if runs_n or check_pins:
            _warn(
                f"{runs_n:,} unreferenced LLM call record(s) are over your cap. "
                f"Recovery of abandoned calls can increase this count. "
                f"Removing them applies to EVERY device you sync with. Runs still "
                f"referenced by an artifact are kept regardless."
            )
        if not typer.confirm("Proceed?"):
            _warn("Cancelled; nothing was deleted.")
            raise typer.Exit(code=1)

    removed, freed = gc_mod.sweep(plan.reclaimable)
    try:
        pruned, receipt_freed = gc_mod.prune_sessions_with_receipts(paths, config)
    except gc_mod.UnreadableSessionStore as exc:
        # Report and leave it alone. Rewriting a store we cannot parse would
        # destroy whatever it holds, and the cache sweep above is unrelated.
        pruned, receipt_freed = 0, 0
        _warn(f"Chat store left untouched: sessions.json is unreadable ({exc}).")
    # A successful age prune already swept every confirmed tombstone,
    # including manual deletions. Only the manual-only case needs a pass.
    if receipt_bytes and not pruned:
        receipt_freed = terminal_receipt_bytes(paths.root, apply=True)
    runs_removed = gc_mod.apply_prompt_run_cap(paths.state_db, keep)
    if json_output:
        _print_json({"removed": removed, "bytes_freed": freed, "sessions_pruned": pruned, "receipt_bytes_freed": receipt_freed, "prompt_runs_pruned": runs_removed})
    else:
        if removed:
            _ok(f"Removed {removed} director(ies), freed {gc_mod._human(freed)}.")
        if receipt_freed:
            _ok(f"Reclaimed {receipt_freed:,} bytes from deleted chat receipts.")
        if pruned:
            _ok(f"Removed {pruned} chat session(s) past the retention window.")
        if runs_removed:
            _ok(f"Removed {runs_removed:,} unreferenced LLM call record(s).")
        if not removed and not pruned and not runs_removed and not receipt_freed:
            _ok("Nothing to reclaim.")
