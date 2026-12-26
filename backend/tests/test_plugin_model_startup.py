"""A model pair belongs to one isolated Knowledge command, never the next request."""
import threading

import pytest

from curator import config as cfg
from curator import constants as consts
from curator import db, llm, model_setup, plugin_api, query, search
from curator.retrieval import providers
from curator.retrieval.engine import EngineResult, HybridEngine
from curator.retrieval.models import DerivedQuery


@pytest.fixture
def setup(tmp_path, monkeypatch):
    paths = cfg.WikiPaths(tmp_path)
    db.init_db(paths.state_db)
    for name in (consts.DEFAULT_EMBED_GGUF_FILE, consts.DEFAULT_RERANK_GGUF_FILE):
        (tmp_path / name).write_bytes(b"weights")
    config = {"llm": {"primary": "codex-cli::example"}, "search": {
        "embedding": f"llama-cpp::{consts.DEFAULT_EMBED_MODEL}",
        "reranker": f"llama-cpp::{consts.DEFAULT_RERANK_MODEL}", "query_expansion": False,
    }}
    monkeypatch.setattr(cfg, "load_config", lambda _: config)
    monkeypatch.setattr(model_setup, "models_cache_dir", lambda: tmp_path)
    monkeypatch.setattr(llm, "build_client", lambda _: llm.CodexCliClient("example"))
    calls = []
    ready = threading.Event()

    def encoder(*args, **kw):
        calls.append("encoder")
        return object()

    def ranker(*args, **kw):
        calls.append("ranker")
        ready.set()
        return object()

    monkeypatch.setattr(providers, "build_embedder", encoder)
    monkeypatch.setattr(providers, "build_reranker", ranker)
    monkeypatch.setattr(model_setup, "unload_configured_ollama_models", lambda *_: calls.append("guard"))
    monkeypatch.setattr(HybridEngine, "search", lambda *a, **kw: calls.append("search") or EngineResult())
    return paths, config, calls, ready


@pytest.mark.parametrize("case", ["ready", "veto", "error", "config", "file", "failure"])
def test_cli_loads_only_weights_during_external_derivation(setup, monkeypatch, case):
    from curator.retrieval import model_startup

    paths, config, calls, ready = setup
    monkeypatch.setattr(model_startup, "_apple_silicon", lambda: True)
    if case == "failure":
        rank = providers.build_reranker

        def missing_first_ranker(*args):
            first = not ready.is_set()
            loaded = rank(*args)
            return None if first else loaded

        monkeypatch.setattr(providers, "build_reranker", missing_first_ranker)

    def derive(*args):
        assert ready.wait(2)
        assert calls == ["encoder", "ranker"]
        calls.append("verdict")
        if case == "error":
            raise ValueError("provider unavailable")
        if case == "config":
            config["search"]["embedding_dim"] = 17
        if case == "file":
            (paths.root / consts.DEFAULT_EMBED_GGUF_FILE).write_bytes(b"changed weights")
        return DerivedQuery("geometry", case != "veto", "lookup", "", status="derived")

    monkeypatch.setattr(query, "derive_search_query", derive)
    with model_startup.plugin_command():
        result = plugin_api.fetch_context(paths, query_text="기하학")
    assert result["ok"] == (case != "error"), result
    assert calls[:3] == ["encoder", "ranker", "verdict"]
    if case in ("veto", "error"):
        assert len(calls) == 3
    else:
        assert calls[-1] == "search"
        assert calls.count("encoder") == (1 if case == "ready" else 2)
    # No constructor or pending result can outlive the request.
    calls.clear()
    search.query(paths, "test", persist=False)
    assert calls == ["guard", "encoder", "ranker", "search"]


@pytest.mark.parametrize("case", [
    "ordinary", "ollama", "fallback", "custom", "disabled", "platform", "missing",
    "embedding_gguf_repo", "reranker_gguf_repo",
])
def test_unsupported_configuration_does_not_speculate(setup, monkeypatch, case):
    from curator.retrieval import model_startup

    paths, config, calls, _ = setup
    monkeypatch.setattr(model_startup, "_apple_silicon", lambda: case != "platform")
    if case == "ollama":
        config["llm"]["primary"] = "ollama::local"
    if case == "fallback":
        config["llm"]["fallback"] = "ollama::local"
    if case.endswith("_gguf_repo"):
        # A custom download can reuse the exact cache path of a bundled model.
        config["search"][case] = "user/custom"
    if case == "custom":
        custom = paths.root / "custom.gguf"
        custom.write_bytes(b"custom")
        config["search"]["embedding_model_path"] = str(custom)
    if case == "disabled":
        config["search"]["rerank"] = False
    if case == "missing":
        (paths.root / consts.DEFAULT_RERANK_GGUF_FILE).unlink()
    monkeypatch.setattr(query, "derive_search_query", lambda *a: DerivedQuery("", False, "", "", status="derived"))
    if case == "ordinary":
        plugin_api.fetch_context(paths, query_text="edit")
    else:
        with model_startup.plugin_command():
            plugin_api.fetch_context(paths, query_text="edit")
    assert not calls


@pytest.mark.parametrize("admitted", [True, False])
def test_unavailable_worker_preserves_classification_and_setup(setup, monkeypatch, admitted):
    from curator.retrieval import model_startup

    paths, _, calls, _ = setup
    monkeypatch.setattr(model_startup, "_apple_silicon", lambda: True)

    def unavailable(thread):
        raise RuntimeError("can't start new thread")

    def derive(*args):
        calls.append("verdict")
        return DerivedQuery("geometry", admitted, "lookup", "", status="derived")

    monkeypatch.setattr(threading.Thread, "start", unavailable)
    monkeypatch.setattr(query, "derive_search_query", derive)
    with model_startup.plugin_command():
        result = plugin_api.fetch_context(paths, query_text="기하학")
    assert result["ok"], result
    assert calls == ["verdict"] + (["guard", "encoder", "ranker", "search"] if admitted else [])


def test_only_validated_pair_permits_one_initial_read(setup, monkeypatch):
    from curator.retrieval import model_startup

    _, config, _, ready = setup
    monkeypatch.setattr(model_startup, "_apple_silicon", lambda: True)
    assert not model_startup.claim_read_ahead()
    with model_startup.plugin_command():
        model_startup.begin(config)
        assert ready.wait(2)
        # A ready worker is not admission. A veto never consumes the pair.
        assert not model_startup.claim_read_ahead()
        model_startup.confirm_knowledge()
        assert not model_startup.claim_read_ahead()
        assert model_startup.take(config) is not None
        assert model_startup.claim_read_ahead()
        assert not model_startup.claim_read_ahead()
    with model_startup.plugin_command():
        model_startup.begin(config)
        model_startup.confirm_knowledge()
        config["search"]["rerank"] = False
        assert model_startup.take(config) is None
        assert not model_startup.claim_read_ahead()


@pytest.mark.parametrize("status, verdict, expected", [
    ("derived", True, [True]), ("derived", False, []),
    ("fallback", True, [False]), ("fallback", False, [False]),
])
def test_only_confirmed_question_arms_hint(setup, monkeypatch, status, verdict, expected):
    from curator.retrieval import model_startup

    paths, _, calls, _ = setup
    monkeypatch.setattr(model_startup, "_apple_silicon", lambda: True)
    derived = DerivedQuery("geometry" if verdict else "", verdict, "lookup", "", status=status)
    monkeypatch.setattr(query, "derive_search_query", lambda *a: derived)
    permissions = []

    def inspect(*args, **kwargs):
        permissions.append(model_startup.claim_read_ahead())
        return EngineResult()

    monkeypatch.setattr(HybridEngine, "search", inspect)
    with model_startup.plugin_command():
        result = plugin_api.fetch_context(paths, query_text="기하학")
    assert result["ok"]
    assert permissions == expected
    assert calls == ["encoder", "ranker"]
