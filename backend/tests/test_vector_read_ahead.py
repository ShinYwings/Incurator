"""A sequential cache hint must never supply rankings or hold SQLite locks."""
import os
import subprocess
from pathlib import Path
from threading import Event

import pytest

from curator import db
from curator.retrieval import engine, model_startup, vector


@pytest.mark.parametrize("case", ["small", "large", "other", "relative", "directory", "link", "volume"])
def test_exclude_unsuitable_database(tmp_path, monkeypatch, case):
    path = tmp_path.resolve() / "state.sqlite"
    if case == "directory":
        path.mkdir()
    else:
        if case == "other":
            path = path.with_name("different.sqlite")
        with path.open("wb") as file:
            file.truncate({"small": (64 << 20) - 1, "large": (512 << 20) + 1}.get(case, 64 << 20))
        if case == "link":
            target = path.rename(path.with_name("target"))
            path.symlink_to(target)
        if case == "relative":
            monkeypatch.chdir(tmp_path)
            path = Path(path.name)
    # A developer's temporary directory can itself be on another volume.
    fields = list(path.stat())
    fields[2] = Path("/").stat().st_dev + int(case == "volume")
    info = os.stat_result(fields)
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("ineligible read"))
    vector._read_ahead(path, info)


@pytest.mark.parametrize("case", ["success", "failed", "timeout", "missing"])
def test_hint_never_replaces_authoritative_read(tmp_path, monkeypatch, case):
    path = tmp_path.resolve() / "state.sqlite"
    db.init_db(path)
    # Use the measured size for the guard without expanding a live SQLite file.
    fields = list(path.stat())
    fields[2] = Path("/").stat().st_dev
    fields[6] = 512 << 20
    info = os.stat_result(fields)
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        assert argv == ["/usr/bin/head", "-c", str(info.st_size), str(path)]
        assert all(kw[key] == subprocess.DEVNULL for key in ("stdin", "stdout", "stderr"))
        assert kw["timeout"] == 1 and not kw.get("shell") and not kw["env"]
        if case == "timeout":
            raise subprocess.TimeoutExpired(argv, 1)
        if case == "missing":
            raise FileNotFoundError(argv[0])
        return subprocess.CompletedProcess(argv, 1 if case == "failed" else 0)

    original = vector._read_ahead
    encoded = Event()

    def rows(*args):
        calls.append("SQL")
        encoded.set()
        return []

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(vector, "_read_ahead", lambda p, _: original(p, info))
    monkeypatch.setattr(vector, "_read_rows", rows)
    assert vector._read_during_encode(path, "local", "model", encoded, True) == []
    assert len(calls) == 2 and calls[1] == "SQL"
    assert vector._read_during_encode(path, "local", "model", encoded, True) is None
    assert len(calls) == 2


@pytest.mark.parametrize("failure", [False, True])
def test_finished_encode_during_hint_skips_speculative_sql(tmp_path, monkeypatch, failure):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    warming = Event()
    finished = Event()
    reads = []

    def warm(*args):
        warming.set()
        assert finished.wait(2)

    class Encoder:
        provider, model = "local", "model"

        def embed(self, texts):
            assert warming.wait(2)
            if failure:
                raise ValueError("invalid query")
            return [[1.0]]

    monkeypatch.setattr(engine, "_can_overlap", lambda *a: True)
    monkeypatch.setattr(model_startup, "claim_read_ahead", lambda: True)
    monkeypatch.setattr(vector, "_read_ahead", warm)
    monkeypatch.setattr(vector, "_read_rows", lambda *a: reads.append("SQL") or [])
    # Use the actual release signal to avoid racing the encoder return.
    real = vector._read_during_encode

    def observe(p, provider, model, encoded, hint):
        nonlocal finished
        finished = encoded
        return real(p, provider, model, encoded, hint)

    monkeypatch.setattr(vector, "_read_during_encode", observe)
    result = engine.HybridEngine(path, embedder=Encoder())._vector_list("lookup", None)
    assert bool(result.warning) == failure
    assert reads == ([] if failure else ["SQL"])


@pytest.mark.parametrize("first_parallel", [True, False])
def test_expansion_cannot_repeat_first_hint(tmp_path, monkeypatch, first_parallel):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    requests = iter([True, False])
    eligible = iter([first_parallel, True])
    worker = Event()
    hints = []

    class Encoder:
        provider, model = "local", "model"

        def embed(self, texts):
            if first_parallel or texts == ["expanded"]:
                assert worker.wait(2)
            return [[1.0]]

    def read(*args):
        worker.set()
        return []

    monkeypatch.setattr(engine, "_can_overlap", lambda *a: next(eligible))
    monkeypatch.setattr(model_startup, "claim_read_ahead", lambda: next(requests))
    monkeypatch.setattr(vector, "_read_ahead", lambda p, _: hints.append(p))
    monkeypatch.setattr(vector, "_read_rows", read)
    search = engine.HybridEngine(path, embedder=Encoder())
    for query in ("raw", "expanded"):
        worker.clear()
        assert not search._vector_list(query, None).warning
    assert hints == ([path] if first_parallel else [])
