"""Native rank pooling on Apple Silicon keeps the CPU model as a fallback."""
import platform
import sys
from types import SimpleNamespace

import pytest

from curator import constants
from curator.retrieval.providers import LlamaCppReranker


@pytest.mark.parametrize(('system', 'arch', 'probe', 'failed_load', 'model', 'expected'), [
    ('Darwin', 'arm64', True, False, 'qwen3-reranker-0.6b', [-1]),
    ('Darwin', 'arm64', True, True, 'qwen3-reranker-0.6b', [-1, 0]),
    ('Darwin', 'arm64', None, False, 'qwen3-reranker-0.6b', [0]),
    ('Darwin', 'arm64', False, False, 'qwen3-reranker-0.6b', [0]),
    ('Darwin', 'arm64', 'error', False, 'qwen3-reranker-0.6b', [0]),
    ('Darwin', 'arm64', True, False, 'other-ranker', [0]),
    ('Darwin', 'x86_64', True, False, 'qwen3-reranker-0.6b', [0]),
    ('Linux', 'arm64', True, False, 'qwen3-reranker-0.6b', [0]),
    ('Linux', 'x86_64', True, False, 'qwen3-reranker-0.6b', [-1]),
    ('Linux', 'x86_64', True, True, 'qwen3-reranker-0.6b', [-1, 0]),
    ('Linux', 'x86_64', False, False, 'qwen3-reranker-0.6b', [0]),
    ('Linux', 'x86_64', True, False, 'custom', [0]),
])
def test_rank_device(monkeypatch, system, arch, probe, failed_load, model, expected):
    layers = []
    def supports():
        if probe == 'error':
            raise RuntimeError('unavailable')
        return probe

    def load(**kwargs):
        layers.append(kwargs.get('n_gpu_layers', 0))
        if layers[-1] and failed_load:
            raise ValueError('unavailable')
        return _RankRuntime()

    fake = SimpleNamespace(Llama=load, LLAMA_POOLING_TYPE_RANK=4, llama_get_embeddings_seq=lambda ctx, i: ctx.ptr(i))
    if probe is not None:
        fake.llama_supports_gpu_offload = supports
    monkeypatch.setitem(sys.modules, 'llama_cpp', fake)
    monkeypatch.setattr(platform, 'system', lambda: system)
    monkeypatch.setattr(platform, 'machine', lambda: arch)
    ranker = LlamaCppReranker(model, constants.DEFAULT_RERANK_GGUF_FILE, bundled=True)
    assert ranker.score('q', ['match', 'irrelevant'] * 20) == [1.0, 0.0] * 20
    assert layers == expected


def test_default_qwen_context_matches_existing_token_batch(monkeypatch):
    from curator.retrieval.providers import LlamaCppEmbedder

    opts = []
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(Llama=lambda **kw: opts.append(kw), LLAMA_POOLING_TYPE_RANK=4))
    LlamaCppEmbedder(constants.DEFAULT_EMBED_MODEL, "e")
    LlamaCppReranker(constants.DEFAULT_RERANK_MODEL, "r")
    LlamaCppEmbedder("custom", "other", n_ctx=8192)
    assert [kw["n_ctx"] for kw in opts] == [512, 512, 8192]


class _RankRuntime:
    """Single-sequence fixture. Reading a hidden-width slice must always fail."""

    n_batch = 512

    def __init__(self):
        self._batch = SimpleNamespace(reset=self.clear, add_sequence=self.add)
        self._ctx = SimpleNamespace(kv_cache_clear=self.clear, decode=self.decode, ctx=self,
                                    pooling_type=self.pooling_type)
        self.pairs = []
        self.tokens = []
        self.fault = ""

    def pooling_type(self):
        return 1 if self.fault == "pool" else 4

    def tokenize(self, raw):
        return [] if self.fault == "empty" else list(raw)

    def clear(self):
        self.tokens = []

    def reset(self):
        self.clear()

    def add(self, tokens, seq, outputs):
        assert seq == 0 and outputs and 0 < len(tokens) <= self.n_batch
        self.pairs.append(bytes(tokens))

    def decode(self, batch):
        assert batch is self._batch
        if self.fault == "decode":
            raise RuntimeError("failed decode")
        self.tokens = self.pairs[-1]

    def ptr(self, seq):
        assert seq == 0
        return None if self.fault == "missing" else self

    def __getitem__(self, index):
        assert self.tokens and type(index) is int and index == 0
        return float(self.tokens.endswith(b"match"))


@pytest.mark.parametrize("fault", ["missing", "empty", "pool", "decode"])
def test_rank_output_read_in_bounds_and_reset_after_failure(monkeypatch, fault):
    runtime = _RankRuntime()
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        Llama=lambda **kw: runtime, LLAMA_POOLING_TYPE_RANK=4,
        llama_get_embeddings_seq=lambda ctx, i: ctx.ptr(i),
    ))
    ranker = LlamaCppReranker("model", "dummy")
    runtime.fault = fault
    with pytest.raises((ValueError, RuntimeError)):
        ranker.score("q", ["a"])
    assert not runtime.tokens
    runtime.fault = ""
    assert ranker.score("질문", ["match", "x" * 800]) == [1.0, 0.0]
    assert runtime.pairs[-2:] == [
        ranker._format("질문", text).encode()[:runtime.n_batch] for text in ("match", "x" * 800)
    ]
    assert not runtime.tokens


class _CausalRankRuntime(_RankRuntime):
    """Keep decoded tokens separate from the reusable native input batch."""

    def __init__(self):
        super().__init__()
        self.metadata = {"general.architecture": "qwen3", "general.basename": "Qwen3-Reranker"}
        self._batch.set_batch = self.append_suffix
        self._ctx.memory = 1
        self._ctx.kv_cache_clear = self.evict
        self._ctx.kv_cache_seq_rm = self.trim
        self.kv = b""
        self.offsets = []
        self.trim_ok = True

    def evict(self):
        self.kv = b""

    def trim(self, seq, start, end):
        assert seq == 0 and 0 < start < len(self.kv) and end == -1
        self.kv = self.kv[:start]
        return self.trim_ok

    def add(self, tokens, seq, outputs):
        assert not self.kv
        self.offsets.append(0)
        super().add(tokens, seq, outputs)

    def append_suffix(self, tokens, offset, outputs):
        assert len(tokens) >= 16 and offset == len(self.kv) and outputs
        self.offsets.append(offset)
        self.pairs.append(self.kv + bytes(tokens))

    def decode(self, batch):
        super().decode(batch)
        self.kv = self.tokens


@pytest.fixture
def causal_ranker(monkeypatch):
    runtime = _CausalRankRuntime()
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        Llama=lambda **kw: runtime, LLAMA_POOLING_TYPE_RANK=4,
        llama_get_embeddings_seq=lambda ctx, i: ctx.ptr(i),
    ))
    return LlamaCppReranker(constants.DEFAULT_RERANK_MODEL, constants.DEFAULT_RERANK_GGUF_FILE, bundled=True), runtime


def test_rank_shared_prefix_preserves_every_pair_and_clears_between_queries(causal_ranker):
    ranker, runtime = causal_ranker
    # Include a duplicate, a short pair, a truncated passage and a second
    # unrelated question. All decoded tokens must equal full-pair scoring.
    passages = ["match", "", "x" * 870, "match"] * 10
    for q in ("카메라 포즈", "new question"):
        assert ranker.score(q, passages) == [1.0, 0.0, 0.0, 1.0] * 10
        assert runtime.pairs[-40:] == [ranker._format(q, p).encode()[:512] for p in passages]
        assert runtime.offsets[-40] == 0 and min(runtime.offsets[-39:]) > 0
        assert not runtime.kv


@pytest.mark.parametrize("case", [
    "unsupported", "refused", "not_implemented", "noncausal", "custom", "missing_set_batch", "no_metadata",
])
def test_rank_unsupported_prefix_still_scores_all_full_pairs(causal_ranker, case):
    ranker, runtime = causal_ranker
    if case == "unsupported":
        runtime._ctx.memory = None
    elif case == "refused":
        runtime.trim_ok = False
    elif case == "not_implemented":
        def unsupported(*args):
            raise NotImplementedError
        runtime._ctx.kv_cache_seq_rm = unsupported
    elif case == "no_metadata":
        runtime.metadata = None
    elif case == "noncausal":
        runtime.metadata["qwen3.attention.causal"] = "false"
    elif case == "custom":
        runtime.metadata["general.architecture"] = "custom"
    else:
        del runtime._batch.set_batch
    assert ranker.score("q", ["match", "other", "match"]) == [1.0, 0.0, 1.0]
    assert runtime.offsets == [0, 0, 0] and not runtime.kv


def test_rank_prefix_never_survives_missing_logit(causal_ranker, monkeypatch):
    ranker, runtime = causal_ranker
    # The first score is valid. A failed suffix must not publish partial
    # scores or leave stale positions for a subsequent query.
    ptr = runtime.ptr
    monkeypatch.setattr(runtime, "ptr", lambda seq: None if len(runtime.pairs) == 2 else ptr(seq))
    with pytest.raises(ValueError, match="missing reranker logit"):
        ranker.score("first", ["match", "missing"])
    assert runtime.offsets[1] > 0 and not runtime.kv
    assert ranker.score("next", ["match"]) == [1.0] and runtime.offsets[-1] == 0


@pytest.mark.parametrize("case", ["default", "implicit", "override", "repo", "filename", "alias"])
def test_rank_fast_path_requires_default_cache_identity(monkeypatch, tmp_path, case):
    from curator.retrieval.providers import build_reranker

    # The cache filename may be shared by unrelated GGUF repositories.
    # A private file can also have matching metadata and a matching basename.
    monkeypatch.setenv("INCURATOR_MODELS_DIR", str(tmp_path))
    cached = tmp_path / constants.DEFAULT_RERANK_GGUF_FILE
    cached.write_bytes(b"model")
    search = {"reranker": f"llama-cpp::{constants.DEFAULT_RERANK_MODEL}"}
    if case != "implicit":
        search["reranker_model_path"] = str(cached)
    if case == "override":
        other = tmp_path / "private" / cached.name
        other.parent.mkdir()
        other.write_bytes(b"model")
        search["reranker_model_path"] = str(other)
    elif case == "repo":
        search["reranker_gguf_repo"] = "other/repository"
    elif case == "filename":
        search["reranker_gguf_file"] = "custom.gguf"
    elif case == "alias":
        cached.unlink()
        target = tmp_path / "custom.gguf"
        target.write_bytes(b"model")
        cached.symlink_to(target)
    runtime = _CausalRankRuntime()
    layers = []

    def load(**kwargs):
        layers.append(kwargs["n_gpu_layers"])
        return runtime

    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        Llama=load, LLAMA_POOLING_TYPE_RANK=4, llama_supports_gpu_offload=lambda: True,
        llama_get_embeddings_seq=lambda ctx, i: ctx.ptr(i),
    ))
    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")
    ranker = build_reranker(search)
    assert ranker.score("q", ["match", "other"]) == [1.0, 0.0]
    default = case in ("default", "implicit")
    assert layers == ([-1] if default else [0])
    assert runtime.offsets == [0, 0]


@pytest.mark.parametrize("device", ["linux_gpu", "load_failure", "cpu", "metal"])
def test_rank_prefix_depends_on_loaded_device(monkeypatch, device):
    runtime = _CausalRankRuntime()
    loads = []

    def load(**kwargs):
        layers = kwargs["n_gpu_layers"]
        loads.append(layers)
        if layers and device == "load_failure":
            raise ValueError("device unavailable")
        return runtime

    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(
        Llama=load, LLAMA_POOLING_TYPE_RANK=4, llama_supports_gpu_offload=lambda: device != "cpu",
        llama_get_embeddings_seq=lambda ctx, i: ctx.ptr(i),
    ))
    monkeypatch.setattr(platform, "system", lambda: "Darwin" if device == "metal" else "Linux")
    monkeypatch.setattr(platform, "machine", lambda: "arm64" if device == "metal" else "x86_64")
    ranker = LlamaCppReranker(constants.DEFAULT_RERANK_MODEL, constants.DEFAULT_RERANK_GGUF_FILE, bundled=True)
    assert ranker.score("q", ["match", "other"] * 20) == [1.0, 0.0] * 20
    assert loads == {"load_failure": [-1, 0], "cpu": [0]}.get(device, [-1])
    if device == "linux_gpu":
        assert runtime.offsets == [0] * 40
    else:
        assert runtime.offsets[0] == 0 and min(runtime.offsets[1:]) > 0
