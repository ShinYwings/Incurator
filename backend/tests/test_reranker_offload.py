"""Native rank pooling on Apple Silicon keeps the CPU model as a fallback."""
import platform
import sys
from types import SimpleNamespace

import pytest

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
    ranker = LlamaCppReranker(model, 'demo.gguf')
    assert ranker.score('q', ['match', 'irrelevant'] * 20) == [1.0, 0.0] * 20
    assert layers == expected


def test_default_qwen_context_matches_existing_token_batch(monkeypatch):
    from curator import constants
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
