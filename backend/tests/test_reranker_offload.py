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
        return SimpleNamespace(embed=lambda passage: [float(passage.endswith('match')), 0.0])

    fake = SimpleNamespace(Llama=load)
    if probe is not None:
        fake.llama_supports_gpu_offload = supports
    monkeypatch.setitem(sys.modules, 'llama_cpp', fake)
    monkeypatch.setattr(platform, 'system', lambda: system)
    monkeypatch.setattr(platform, 'machine', lambda: arch)
    ranker = LlamaCppReranker(model, 'demo.gguf')
    assert ranker.score('q', ['match', 'irrelevant'] * 20) == [1.0, 0.0] * 20
    assert layers == expected
