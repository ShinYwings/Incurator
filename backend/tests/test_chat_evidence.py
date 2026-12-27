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


def test_mcp_uses_request_metadata_without_exposing_a_model_argument(tmp_path, monkeypatch):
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
            res = await client.call_tool("observe", {}, meta={"incurator/chat-diagnostics": launch(paths)})
            assert not res.isError and res.content[0].text == "l"
            plain = await client.call_tool("observe", {})
            assert plain.content[0].text == "none"

    asyncio.run(run())
