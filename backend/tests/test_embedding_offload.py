"""Exercise the corpus device boundary without loading a GGUF or any network client."""

import platform
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from curator import constants, db, search
from curator.commands import core
from curator.retrieval import embedding, providers


@pytest.fixture()
def native(tmp_path, monkeypatch):
    path = tmp_path / constants.DEFAULT_EMBED_GGUF_FILE
    path.touch()
    state = SimpleNamespace(
        config={"embedding": f"llama-cpp::{constants.DEFAULT_EMBED_MODEL}",
                "embedding_model_path": str(path)},
        events=[], probe=True, failure="", cpu_bad=False,
    )

    def supports():
        if state.probe == "error":
            raise RuntimeError("device discovery failed")
        return state.probe

    def load(**options):
        layers = options.get("n_gpu_layers", 0)
        state.events.append(("load", layers))
        assert options["pooling_type"] == 9 and options["embedding"]
        if layers:
            assert options["n_ctx"] == 512
            if state.failure == "load":
                raise RuntimeError("Metal unavailable")

        def embed(inputs):
            texts = [inputs] if isinstance(inputs, str) else list(inputs)
            state.events.append(("embed", layers, texts))
            rows = np.zeros((len(texts), constants.DEFAULT_EMBED_DIM))  # [B, D]
            rows[:, int(bool(layers))] = 1
            if layers:
                if state.failure in {"raise", "cleanup"}:
                    raise RuntimeError("device lost")
                if state.failure == "count":
                    return rows[:-1].tolist()
                if state.failure == "dim":
                    return rows[:, :-1].tolist()
                if state.failure == "zero":
                    rows[-1] = 0
                if state.failure == "subnormal":
                    # A nonzero float32 norm can still produce an invalid
                    # direction when the squared norm is subnormal.
                    rows[-1] *= 1e-22
                if state.failure == "nan":
                    rows[-1, 0] = np.nan
                if state.failure == "overflow":
                    rows[-1, 0] = 1e30
            elif state.cpu_bad:
                rows[-1] = 0
            return rows.tolist()

        def close():
            state.events.append(("close", layers))
            if state.failure == "cleanup":
                raise RuntimeError("device cleanup failed")

        return SimpleNamespace(embed=embed, close=close)

    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        Llama=load, llama_supports_gpu_offload=supports, LLAMA_POOLING_TYPE_LAST=9,
    ))
    return state


@pytest.mark.parametrize("command", ["update_index", "reindex"])
def test_only_indexing_offloads(native, tmp_path, monkeypatch, command):
    paths = SimpleNamespace(state_db=tmp_path / "state.sqlite")
    db.init_db(paths.state_db)
    db.upsert_community_report(paths.state_db, community_key="test", title="Test", full_content="A fact")
    monkeypatch.setattr(core, "_resolve_root_or_die", lambda: paths)
    monkeypatch.setattr(core.cfg, "load_config", lambda paths: {"search": native.config})
    monkeypatch.setattr(search, "_free_ollama_vram_before_llama_cpp", lambda *a, **kw: None)
    if command == "reindex":
        core.reindex(embed=True)
    else:
        assert search.update_index(paths, embed=True).embedded
    assert native.events[0] == ("load", -1)
    model = providers.build_embedder(native.config)
    assert model.embed_query(["depth"])[0][0] == 1
    assert native.events[-2] == ("load", 0)
    assert native.events[-1][2][0].endswith("\nQuery: depth")
    assert embedding.current_embedding_coverage(paths.state_db, model.provider, model.model) == (1, 1)


@pytest.mark.parametrize("condition", ["other_os", "intel", "custom_model", "custom_file",
                                       "no_device", "missing_probe", "probe_error", "load"])
def test_unavailable_or_unqualified_uses_cpu(native, tmp_path, monkeypatch, condition):
    if condition == "other_os":
        monkeypatch.setattr(platform, "system", lambda: "Linux")
    elif condition == "intel":
        monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    elif condition == "custom_model":
        native.config["embedding"] = "llama-cpp::custom"
    elif condition == "custom_file":
        custom = tmp_path / "custom.gguf"
        custom.touch()
        native.config["embedding_model_path"] = str(custom)
    elif condition == "missing_probe":
        del sys.modules["llama_cpp"].llama_supports_gpu_offload
    elif condition == "load":
        native.failure = "load"
    else:
        native.probe = "error" if condition == "probe_error" else False
    model = providers.build_embedder(native.config, for_corpus=True)
    assert model.embed(["x"])[0][0] == 1
    assert native.events[:-1] == ([("load", -1)] if condition == "load" else []) + [("load", 0)]


@pytest.mark.parametrize("failure", ["raise", "cleanup", "count", "dim", "zero", "nan", "overflow", "subnormal"])
def test_retry_whole_batch_once_and_stay_on_cpu(native, failure):
    model = providers.build_embedder(native.config, for_corpus=True)
    assert model.embed(["first"])[0][1] == 1
    native.failure = failure
    texts = ["first input", "second input"]
    assert [v[0] for v in model.embed(texts)] == [1, 1]
    assert model.embed(["later"])[0][0] == 1
    assert native.events[2:] == [
        ("embed", -1, texts), ("close", -1), ("load", 0),
        ("embed", 0, texts), ("embed", 0, ["later"]),
    ]


def test_retry_when_only_packing_norm_overflows(native, monkeypatch):
    # Reproduce the observed disagreement on any BLAS build. Keep the real
    # float32 packing norm and make only the batched reduction stay finite.
    norm = np.linalg.norm

    def finite_batch(values, *args, **kwargs):
        if values.ndim == 2:
            values = values.astype(np.float64)  # [B, D]
        return norm(values, *args, **kwargs)

    monkeypatch.setattr(np.linalg, "norm", finite_batch)
    native.failure = "overflow"
    model = providers.build_embedder(native.config, for_corpus=True)
    texts = ["first input", "second input"]
    rows = model.embed(texts)  # [B, D]
    assert native.events[-1] == ("embed", 0, texts)
    assert [embedding.pack_vector(row)[1] for row in rows] == [constants.DEFAULT_EMBED_DIM] * 2


def test_query_on_shared_instance_always_uses_cpu(native, caplog):
    model = providers.build_embedder(native.config, for_corpus=True)
    native.failure = "cleanup"
    assert model.embed_query(["query"])[0][0] == 1
    assert native.events[:3] == [("load", -1), ("close", -1), ("load", 0)]
    assert "cleanup" in caplog.text


def test_failed_cpu_retry_has_no_partial_write(native, tmp_path):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    for key in ["a", "b"]:
        db.upsert_search_document(path, record_type="knowledge_unit", record_id=key,
                                  title=key, body=key, content_hash=key, dependency_hash=key)
    embedding.materialize_chunks(path)
    native.failure = "raise"
    native.cpu_bad = True
    model = providers.build_embedder(native.config, for_corpus=True)
    result = embedding.embed_corpus(path, model)
    assert result.failures == 2 and result.warning
    assert embedding.current_embedding_coverage(path, model.provider, model.model) == (2, 0)
    native.cpu_bad = False
    assert embedding.embed_corpus(path, model).embedded == 2
