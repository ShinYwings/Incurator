"""Crash and offline boundaries for the schema 15 session mirror."""

import asyncio
import json
import sqlite3
from pathlib import Path

import pytest

from curator import config, db, gc
from curator.session_evidence import (
    chat_context,
    diagnostic_context,
    publish_receipt,
    session_guard,
)


def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(
        config, "get_global_config_dir", lambda: tmp_path / "cache/config"
    )
    monkeypatch.setenv("HOME", str(tmp_path))
    paths = config.WikiPaths(tmp_path / "vault")
    paths.internal.mkdir(parents=True)
    state = paths.state_db
    db.init_db(state)
    return paths


def write(paths, *, timestamp=10, turn="t", deleted=False):
    msg = dict(role="assistant", id="a", turnId=turn, content="")
    obj = dict(id="s", updatedAt=timestamp, messages=[msg])
    store = dict(chatSessions=[obj], deletedSessionIds=["s"] if deleted else [])
    (paths.internal / "sessions.json").write_text(json.dumps(store))


def launch(paths):
    return dict(
        contractVersion=1,
        vaultId=str(paths.root),
        sessionId="s",
        turnId="t",
        assistantMessageId="a",
        launchId="l",
    )


def seed(state):
    from curator.prompt_evidence import capture_provenance

    with db.connect(state) as c:
        obs = capture_provenance(c, [], [], "device", "PTR-aaaaaaaa")
        c.execute(
            """INSERT INTO prompt_runs(trace_id,prompt_id,prompt_version,family,
                     input_hash,created_at,provenance_json) VALUES
                     ('PTR-aaaaaaaa','p','1','test','input','2026-02-01',?)""",
            (obs,),
        )
        c.execute(
            "INSERT INTO prompt_run_owners VALUES ('owner','PTR-aaaaaaaa','binding')"
        )


def owners(state):
    with session_guard(state) as guard, db.connect(state) as c:
        c.execute("BEGIN IMMEDIATE")
        guard.reconcile(c)
        return list(map(tuple, c.execute("SELECT * FROM prompt_session_owners")))


def test_receipt_recovers_after_crash_offline_replacement_and_terminal_delete(
    tmp_path, monkeypatch
):
    paths = vault(tmp_path, monkeypatch)
    write(paths)
    seed(paths.state_db)
    with diagnostic_context(launch(paths)):
        publish_receipt(paths.state_db, "owner")
    # Lose every DB-side publication. The independent receipt suffices.
    with db.connect(paths.state_db) as c:
        for table in ["prompt_run_owners", "prompt_session_owners", "prompt_runs"]:
            c.execute(f"DELETE FROM {table}")
    expected = [("s", "t", "PTR-aaaaaaaa")]
    assert owners(paths.state_db) == expected
    write(paths, timestamp=11, turn="other")
    assert owners(paths.state_db) == []
    write(paths, timestamp=12)
    assert owners(paths.state_db) == expected
    write(paths, deleted=True)
    assert owners(paths.state_db) == []
    write(paths, timestamp=13)
    assert owners(paths.state_db) == []


def test_wrong_vault_and_late_completion_cannot_publish(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    write(paths)
    seed(paths.state_db)
    ctx = launch(paths)
    with (
        diagnostic_context({**ctx, "vaultId": str(tmp_path)}),
        pytest.raises(ValueError),
    ):
        publish_receipt(paths.state_db, "owner")
    for key in ["sessionId", "turnId", "assistantMessageId"]:
        with pytest.raises(ValueError), diagnostic_context({**ctx, key: "../x"}):
            publish_receipt(paths.state_db, "owner")
    write(paths, deleted=True)
    with diagnostic_context(ctx):
        publish_receipt(paths.state_db, "owner")
    assert not (paths.internal / "session-evidence").exists()


def test_corrupt_or_lost_store_cannot_release_known_chat(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    seed(paths.state_db)
    write(paths)
    with diagnostic_context(launch(paths)):
        publish_receipt(paths.state_db, "owner")
    assert owners(paths.state_db)
    for blob in ["{}", "[", '{"chatSessions":[null]}', None]:
        file = paths.internal / "sessions.json"
        file.unlink() if blob is None else file.write_text(blob)
        with pytest.raises(ValueError):
            owners(paths.state_db)
    with sqlite3.connect(paths.state_db) as conn:
        assert conn.execute(
            "SELECT count(*) FROM prompt_session_owners"
        ).fetchone() == (1,)


def test_conflict_newer_than_canonical_is_not_pruned(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    write(paths, timestamp=1)
    (paths.internal / "sessions.json").rename(
        paths.internal / "sessions.sync-conflict-one.json"
    )
    write(paths, timestamp=9000000000000)
    (paths.internal / "sessions.json").replace(
        paths.internal / "sessions.sync-conflict-two.json"
    )
    write(paths, timestamp=1)
    assert gc.prune_sessions(paths, {"gc": {"sessions_retention_days": 1}}) == 0


def test_concurrent_metadata_isolation_and_reset(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    monkeypatch.delenv("INCURATOR_CHAT_DIAGNOSTIC_CONTEXT", raising=False)

    async def worker(token):
        with diagnostic_context({**launch(paths), "launchId": token}):
            await asyncio.sleep(0)
            assert chat_context()["launchId"] == token
        assert chat_context() is None

    async def run():
        await asyncio.gather(worker("first"), worker("second"))

    asyncio.run(run())


def test_mcp_uses_request_metadata_without_exposing_a_model_argument(
    tmp_path, monkeypatch
):
    from mcp.shared.memory import create_connected_server_and_client_session
    from curator.mcp.server import DiagnosticMCP

    paths = vault(tmp_path, monkeypatch)
    server = DiagnosticMCP("incurator")

    @server.tool()
    def observe() -> str:
        return (chat_context() or {}).get("launchId", "none")

    async def run():
        async with create_connected_server_and_client_session(server) as client:
            tools = await client.list_tools()
            assert tools.tools[0].inputSchema.get("properties", {}) == {}
            res = await client.call_tool(
                "observe", {}, meta={"incurator/chat-diagnostics": launch(paths)}
            )
            assert not res.isError and res.content[0].text == "l"
            plain = await client.call_tool("observe", {})
            assert plain.content[0].text == "none"

    asyncio.run(run())


def test_stale_view_cannot_silently_acknowledge_a_receipt(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    write(paths, timestamp=20)
    seed(paths.state_db)
    owners(paths.state_db)
    write(paths, timestamp=1)
    with diagnostic_context(launch(paths)), pytest.raises(ValueError, match="turn"):
        publish_receipt(paths.state_db, "owner")
    assert not (paths.internal / "session-evidence").exists()


def test_prune_reclaims_only_verified_receipts(tmp_path, monkeypatch):
    import uuid

    paths = vault(tmp_path, monkeypatch)
    seed(paths.state_db)
    write(paths, timestamp=1)
    owner = str(uuid.uuid4())
    with db.connect(paths.state_db) as c:
        c.execute("UPDATE prompt_run_owners SET owner_id=?", (owner,))
    with diagnostic_context(launch(paths)):
        publish_receipt(paths.state_db, owner)
    directory = paths.internal / "session-evidence/s/t"
    receipt = directory / f"{owner}.json"
    other = directory / (str(uuid.uuid4()) + ".json")
    other.write_text(
        json.dumps({**json.loads(receipt.read_text()), "extra": "preserve"})
    )
    assert gc.prune_sessions(paths, {"gc": {"sessions_retention_days": 1}}) == 1
    assert other.exists() and not receipt.exists()


@pytest.mark.parametrize("mode", ["manual", "age", "both"])
def test_explicit_gc_reports_actual_receipt_bytes_once(tmp_path, monkeypatch, mode):
    import uuid
    from typer.testing import CliRunner
    from curator.cli import app

    paths = vault(tmp_path, monkeypatch)
    paths.config_file.write_text("testbed: true\ngc:\n  sessions_retention_days: 90\n")
    monkeypatch.setenv("VAULT_ROOT", str(paths.root))
    monkeypatch.setattr(
        "curator.commands.gc._repo_cache_root", lambda: tmp_path / "empty"
    )
    seed(paths.state_db)
    write(paths)
    owner = str(uuid.uuid4())
    with db.connect(paths.state_db) as c:
        c.execute("UPDATE prompt_run_owners SET owner_id=?", (owner,))
    with diagnostic_context(launch(paths)):
        publish_receipt(paths.state_db, owner)
    receipt = paths.internal / "session-evidence/s/t" / (owner + ".json")
    size = receipt.stat().st_size
    store = paths.internal / "sessions.json"
    data = json.loads(store.read_text())
    if mode == "both":
        data["chatSessions"].append({**data["chatSessions"][0], "id": "s2"})
        store.write_text(json.dumps(data))
        with diagnostic_context({**launch(paths), "sessionId": "s2"}):
            publish_receipt(paths.state_db, owner)
    if mode != "age":
        data["deletedSessionIds"] = ["s"]
        store.write_text(json.dumps(data))
    files = list((paths.internal / "session-evidence").glob("*/*/*.json"))
    expected = sum(item.stat().st_size for item in files)
    runner = CliRunner()
    plan = runner.invoke(app, ["gc", "plan", "--json"])
    assert json.loads(plan.stdout)["deleted_receipt_bytes"] == (
        0 if mode == "age" else size
    )
    assert receipt.exists()
    result = runner.invoke(app, ["gc", "run", "--yes", "--json"])
    assert (
        result.exit_code == 0
        and json.loads(result.stdout)["receipt_bytes_freed"] == expected
    )
    assert all(not item.exists() for item in files)


def test_older_peer_cannot_prune_recent_session(tmp_path, monkeypatch):
    paths = vault(tmp_path, monkeypatch)
    write(paths, timestamp=9000000000000)
    owners(paths.state_db)
    write(paths, timestamp=1)
    config = {"gc": {"sessions_retention_days": 1}}
    assert gc.plan_session_prune(paths, config)[0] == 0
    assert gc.prune_sessions(paths, config) == 0
    assert (
        json.loads((paths.internal / "sessions.json").read_text())["deletedSessionIds"]
        == []
    )


@pytest.mark.parametrize("timestamp", [True, float("-inf")])
def test_invalid_clocks_are_not_eligible(tmp_path, monkeypatch, timestamp):
    paths = vault(tmp_path, monkeypatch)
    write(paths, timestamp=timestamp)
    assert gc.plan_session_prune(paths, {"gc": {"sessions_retention_days": 1}})[0] == -1


@pytest.mark.parametrize(
    "invalid",
    [
        {"messages": None},
        {"revisionId": "../escape"},
        {"messages": [{"turnId": ""}]},
        {"messages": [{"promptTraceIds": "PTR-aaaaaaaa"}]},
        {},
    ],
)
def test_malformed_new_winner_cannot_release_last_link(tmp_path, monkeypatch, invalid):
    paths = vault(tmp_path, monkeypatch)
    seed(paths.state_db)
    write(paths)
    with diagnostic_context(launch(paths)):
        publish_receipt(paths.state_db, "owner")
    candidate = {"id": "s", "updatedAt": 20, **invalid}
    (paths.internal / "sessions.json").write_text(
        json.dumps({"chatSessions": [candidate]})
    )
    with pytest.raises(ValueError):
        gc.apply_prompt_run_cap(paths.state_db, 1)
    with db.connect(paths.state_db) as c:
        assert tuple(c.execute("SELECT * FROM prompt_session_owners").fetchone()) == (
            "s",
            "t",
            "PTR-aaaaaaaa",
        )


def test_deferred_manual_links_are_conditional_on_complete_incoming_evidence(
    tmp_path, monkeypatch
):
    paths = vault(tmp_path, monkeypatch)
    msg = dict(id="m", role="user", content="PTR-aaaaaaaa")
    data = {"chatSessions": [{"id": "s", "messages": [msg]}]}
    (paths.internal / "sessions.json").write_text(json.dumps(data))
    with session_guard(paths.state_db) as guard, db.connect(paths.state_db) as c:
        c.execute("BEGIN IMMEDIATE")
        guard.reconcile(c)
        assert guard.unresolved_links == {("s", "m", "PTR-aaaaaaaa")}
        assert not c.execute("SELECT * FROM prompt_session_owners").fetchall()
