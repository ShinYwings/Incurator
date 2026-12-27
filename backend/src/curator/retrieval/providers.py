"""P5: Embedder / Reranker provider family for v0.3.2 DB-native search.

Mirrors ``llm.build_client``: duck-typed provider interfaces plus
``build_embedder()`` / ``build_reranker()`` factories driven by ``settings.yml``
``search.embedding`` / ``search.reranker`` (``provider::model``). Providers are
optional — a missing/unreachable provider returns ``None`` so the engine degrades
to FTS5-only (no embeddings) or RRF order (no rerank) rather than hard-failing.
"""

from __future__ import annotations

import importlib.util
import logging
import platform
from pathlib import Path
from typing import Protocol, runtime_checkable

import httpx

from .. import constants as consts

__all__ = [
    "Embedder",
    "Reranker",
    "OllamaEmbedder",
    "LlamaCppEmbedder",
    "LlamaCppReranker",
    "build_embedder",
    "build_reranker",
    "embedding_identity",
    "embedding_identity_available",
]


@runtime_checkable
class Embedder(Protocol):
    """Turns texts into row vectors. ``fingerprint`` pins the vector space."""

    provider: str
    model: str
    dim: int

    @property
    def fingerprint(self) -> str:  # 'provider::model::dim'
        ...

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector per input text. May raise on transport failure."""
        ...

    def embed_query(self, texts: list[str]) -> list[list[float]]:
        """Return query vectors when the provider has asymmetric instructions."""
        ...


@runtime_checkable
class Reranker(Protocol):
    """Scores (query, passage) pairs; higher = more relevant."""

    provider: str
    model: str

    @property
    def fingerprint(self) -> str:
        ...

    def score(self, query: str, passages: list[str]) -> list[float]:
        ...


def embedding_identity(search_config: dict) -> tuple[str, str] | None:
    """Return the configured embedding provider/model without loading the model."""
    spec = str((search_config or {}).get("embedding") or "").strip()
    if not spec:
        return None
    provider, _, model = spec.partition("::")
    provider = provider.strip()
    model = model.strip()
    if not provider:
        return None
    if provider == consts.BACKEND_OLLAMA:
        model = model or consts.DEFAULT_EMBED_MODEL
    elif provider == "llama-cpp":
        model = model or consts.DEFAULT_EMBED_MODEL
    elif not model:
        return None
    return provider, model


def _llama_cpp_embedding_model_path(search_config: dict) -> Path | None:
    model_path = str((search_config or {}).get("embedding_model_path") or "").strip()
    if model_path:
        path = Path(model_path)
        return path if path.exists() else None

    from ..model_setup import models_cache_dir

    cached = models_cache_dir() / str(
        (search_config or {}).get("embedding_gguf_file") or consts.DEFAULT_EMBED_GGUF_FILE
    )
    if cached.exists() and cached.stat().st_size > 0:
        return cached
    return None


def embedding_identity_available(
    search_config: dict,
    *,
    ollama_host: str | None = None,
) -> bool:
    """Return whether the configured embedding identity is constructible now.

    This is intentionally lighter than ``build_embedder`` for llama-cpp: it
    checks package + model-file availability without loading the GGUF into memory.
    """
    identity = embedding_identity(search_config)
    if identity is None:
        return False
    provider, _model = identity
    if provider == consts.BACKEND_OLLAMA:
        return build_embedder(search_config, ollama_host=ollama_host) is not None
    if provider == "llama-cpp":
        return (
            importlib.util.find_spec("llama_cpp") is not None
            and _llama_cpp_embedding_model_path(search_config) is not None
        )
    return build_embedder(search_config, ollama_host=ollama_host) is not None


class OllamaEmbedder:
    """Ollama ``/api/embed`` backed embedder (e.g. ``bge-m3``, 1024-dim)."""

    def __init__(
        self,
        model: str = consts.DEFAULT_EMBED_MODEL,
        *,
        host: str = consts.DEFAULT_OLLAMA_HOST,
        dim: int = consts.DEFAULT_EMBED_DIM,
        timeout: float = consts.DEFAULT_TIMEOUT,
    ) -> None:
        self.provider = consts.BACKEND_OLLAMA
        self.model = model
        self.host = host.rstrip("/")
        self.dim = dim
        self.timeout = timeout

    @property
    def fingerprint(self) -> str:
        return f"{self.provider}::{self.model}::{self.dim}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.host}/api/embed",
                json={"model": self.model, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()
        embeddings = data.get("embeddings") or []
        if len(embeddings) != len(texts):
            raise ValueError(
                f"embed count mismatch: got {len(embeddings)} for {len(texts)} inputs"
            )
        # pin dim from the live model if the configured default was wrong
        if embeddings and len(embeddings[0]) != self.dim:
            self.dim = len(embeddings[0])
        return [[float(x) for x in vec] for vec in embeddings]

    def embed_query(self, texts: list[str]) -> list[list[float]]:
        return self.embed(texts)


def _coerce_vectors(raw) -> list[list[float]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        return [[float(raw)]]
    if not raw:
        return []
    first = raw[0]
    if isinstance(first, (int, float)):
        return [[float(x) for x in raw]]
    return [[float(x) for x in vec] for vec in raw]


class LlamaCppEmbedder:
    """Qwen3 embedding GGUF via llama-cpp-python.

    Document chunks are embedded raw. Query probes receive a short retrieval
    instruction because Qwen3 embeddings are instruction-aware.
    """

    query_instruction = "Retrieve the most relevant knowledge-base chunk for this query."

    def __init__(
        self,
        model: str,
        model_path: str,
        *,
        dim: int = consts.DEFAULT_EMBED_DIM,
        n_ctx: int | None = None,
        for_corpus: bool = False,
    ) -> None:
        from llama_cpp import Llama  # lazy: optional dependency

        self.provider = "llama-cpp"
        self.model = model
        self.model_path = model_path
        self.dim = dim
        llama_cpp = __import__("llama_cpp")
        # embed() truncates each input at n_batch and flushes before the
        # accumulated tokens exceed that same cap. Keeping a 32K cache for
        # each 512-token decode only adds allocation and cache-clearing work.
        if n_ctx is None:
            n_ctx = 512 if model == consts.DEFAULT_EMBED_MODEL else 32768

        def load(layers: int) -> Llama:
            return Llama(
                model_path=model_path, embedding=True, n_ctx=n_ctx, verbose=False,
                pooling_type=getattr(llama_cpp, "LLAMA_POOLING_TYPE_LAST", 2),
                n_gpu_layers=layers,
            )

        # Only the bundled corpus profile has been compared on both devices.
        # Preserve CPU query arithmetic and custom GGUF dimension discovery.
        self._load = load
        self._llm: Llama | None = None
        self._metal = False
        self._default_corpus = (
            for_corpus and model == consts.DEFAULT_EMBED_MODEL and n_ctx == 512
            and Path(model_path).name == consts.DEFAULT_EMBED_GGUF_FILE
            and dim == consts.DEFAULT_EMBED_DIM
        )
        if (self._default_corpus and platform.system() == "Darwin"
                and platform.machine() == "arm64"):
            try:
                if getattr(llama_cpp, "llama_supports_gpu_offload", lambda: False)():
                    self._llm = load(-1)
                    self._metal = True
                    return
            except Exception as exc:
                logging.getLogger(__name__).warning(
                    "Metal encoder unavailable (%s), retrying on CPU", type(exc).__name__,
                )
        self._llm = load(0)

    @property
    def fingerprint(self) -> str:
        return f"{self.provider}::{self.model}::{self.dim}"

    def _embed_inputs(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._llm is None:
            self._llm = self._load(0)
        raw = self._llm.embed(texts if len(texts) > 1 else texts[0])
        vectors = _coerce_vectors(raw)
        if len(vectors) != len(texts):
            raise ValueError(f"embed count mismatch: got {len(vectors)} for {len(texts)} inputs")
        if self._default_corpus:
            import numpy as np

            # Validate before changing dim or letting the writer see any row.
            # A finite Python float may overflow during float32 normalization.
            with np.errstate(over="ignore", invalid="ignore"):
                matrix = np.asarray(vectors, dtype=np.float32)  # [B, D]
                if matrix.shape != (len(texts), self.dim):
                    raise ValueError("unexpected Qwen3 corpus embedding dimension")
                # Match pack_vector's 1-D reduction. A batched norm can round
                # below float32 overflow and miss the last chance to retry.
                norms = np.apply_along_axis(np.linalg.norm, 1, matrix)  # [B]
            if not np.all(np.isfinite(norms) & (norms > 0)):
                raise ValueError("invalid Qwen3 corpus embedding norm")
            # A subnormal squared length can leave a non-unit direction
            # despite a finite, nonzero divisor. Match pack_vector before
            # leaving the Metal retry boundary. The original rows still
            # enter the writer, so a valid vector is normalized only once.
            normalized = matrix / norms[:, None]  # [B, D] / [B, 1] -> [B, D]
            lengths = np.apply_along_axis(np.linalg.norm, 1, normalized)  # [B]
            if not np.all(np.abs(lengths - 1) <= 1e-3):
                raise ValueError("invalid normalized Qwen3 corpus embedding")
        if vectors and len(vectors[0]) != self.dim:
            self.dim = len(vectors[0])
        return vectors

    def _release_metal(self) -> None:
        # Drop the device before allocating CPU weights on unified memory.
        close = getattr(self._llm, "close", None)
        self._llm = None
        self._metal = False
        if close is not None:
            try:
                close()
            except Exception as exc:
                # A lost device may reject cleanup too. Never reuse that handle.
                logging.getLogger(__name__).warning("Metal encoder cleanup failed (%s)", type(exc).__name__)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if self._metal:
            try:
                return self._embed_inputs(texts)
            except Exception as exc:
                # The native boundary can fail mid-batch. Retry all originals
                # once, outside this handler, then keep subsequent batches on CPU.
                logging.getLogger(__name__).warning(
                    "Metal embedding failed (%s), retrying on CPU", type(exc).__name__,
                )
            self._release_metal()
        return self._embed_inputs(texts)

    def embed_query(self, texts: list[str]) -> list[list[float]]:
        if self._metal:
            self._release_metal()
        prefixed = [f"Instruct: {self.query_instruction}\nQuery: {text}" for text in texts]
        return self._embed_inputs(prefixed)


def build_embedder(
    search_config: dict, *, ollama_host: str | None = None, for_corpus: bool = False,
) -> Embedder | None:
    """Construct an embedder from ``search.embedding`` (``provider::model``).

    Returns ``None`` when no embedding is configured (FTS5-only mode).
    """
    spec = str((search_config or {}).get("embedding") or "").strip()
    if not spec:
        return None
    provider, _, model = spec.partition("::")
    provider, model = provider.strip(), model.strip()
    dim = int((search_config or {}).get("embedding_dim") or consts.DEFAULT_EMBED_DIM)
    if provider == consts.BACKEND_OLLAMA:
        return OllamaEmbedder(
            model=model or consts.DEFAULT_EMBED_MODEL,
            host=(ollama_host or consts.DEFAULT_OLLAMA_HOST),
            dim=dim,
        )
    if provider == "llama-cpp":
        model_path = _llama_cpp_embedding_model_path(search_config)
        if model_path is None:
            return None
        try:
            return LlamaCppEmbedder(
                model or consts.DEFAULT_EMBED_MODEL,
                str(model_path),
                dim=dim,
                for_corpus=for_corpus,
            )
        except Exception:
            return None
    # Other providers (e.g. openai-api text-embedding-3-small) plug in here later.
    return None


class LlamaCppReranker:
    """Qwen3 reranker (or any cross-encoder GGUF) via llama-cpp-python.

    Loaded with rank pooling; ``score`` returns one relevance logit per passage
    (higher = more relevant). All llama-cpp specifics are guarded — a wrong API
    shape or model error raises, and the engine catches it to fall back to
    ``no_rerank`` rather than failing the query. Live validation requires
    ``./setup.sh`` (repo root) plus the GGUF model file.
    """

    # Qwen3-Reranker instruction template. The instruction-formatted input gives
    # markedly sharper relevant/irrelevant separation than a bare "query\tpassage"
    # (about 2x the score gap in practice), which keeps ranking stable.
    _INSTRUCTION = "Given a web search query, retrieve relevant passages that answer the query"

    def __init__(self, model: str, model_path: str, *, n_ctx: int | None = None) -> None:
        from llama_cpp import Llama  # lazy: optional dependency

        self.provider = "llama-cpp"
        self.model = model
        self.model_path = model_path
        # On Apple Silicon CPU evaluation of 40 passages can outlast a whole
        # sidebar request. Keep all passages and the same rank pooling on Metal.
        import llama_cpp

        if not hasattr(llama_cpp, "LLAMA_POOLING_TYPE_RANK"):
            raise ValueError("runtime lacks rank pooling")
        # Rank pooling uses the same 512-token native batch as embedding.
        if n_ctx is None:
            n_ctx = 512 if model == consts.DEFAULT_RERANK_MODEL else 2048

        def load(layers: int) -> Llama:
            return Llama(
                model_path=model_path, embedding=True, n_ctx=n_ctx, verbose=False,
                pooling_type=llama_cpp.LLAMA_POOLING_TYPE_RANK,
                n_gpu_layers=layers,
            )

        if (model == consts.DEFAULT_RERANK_MODEL and platform.system() == "Darwin"
                and platform.machine() == "arm64"):
            try:
                if getattr(llama_cpp, "llama_supports_gpu_offload", lambda: False)():
                    self._llm = load(-1)
                    return
            except Exception:
                # Optional native device discovery and allocation can both fail.
                logging.getLogger(__name__).warning("Metal reranker unavailable, retrying on CPU", exc_info=True)
        self._llm = load(0)

    @property
    def fingerprint(self) -> str:
        return f"{self.provider}::{self.model}"

    def _format(self, query: str, passage: str) -> str:
        return f"<Instruct>: {self._INSTRUCTION}\n<Query>: {query}\n<Document>: {passage}"

    def score(self, query: str, passages: list[str]) -> list[float]:
        # Sequence batching perturbs near ties on Metal. Keep independent
        # pairs and let the engine discard the whole rerank on a missing logit.
        import llama_cpp

        # Llama.embed slices pooled buffers by the hidden width. The RANK
        # contract is float[n_cls_out], often just one value. Mirror the
        # single-sequence decode and copy only the first logit while live.
        llm = self._llm
        batch, ctx = llm._batch, llm._ctx
        if ctx.pooling_type() != llama_cpp.LLAMA_POOLING_TYPE_RANK:
            raise ValueError("model did not select rank pooling")
        scores: list[float] = []  # [N], one primary logit per passage
        for passage in passages:
            tokens = llm.tokenize(self._format(query, passage).encode("utf-8"))[:llm.n_batch]  # [T]
            if not tokens:
                raise ValueError("empty reranker sequence")
            batch.reset()
            try:
                batch.add_sequence(tokens, 0, True)
                ctx.kv_cache_clear()
                ctx.decode(batch)
                output = llama_cpp.llama_get_embeddings_seq(ctx.ctx, 0)  # [n_cls_out]
                if not output:
                    raise ValueError("missing reranker logit")
                scores.append(float(output[0]))
            finally:
                batch.reset()
                ctx.kv_cache_clear()
                llm.reset()
        return scores


def build_reranker(search_config: dict) -> Reranker | None:
    """Construct a reranker from ``search.reranker`` + ``search.reranker_model_path``.

    Returns ``None`` (→ ``no_rerank`` degraded mode) when reranking is disabled,
    no model path is configured, llama-cpp-python is not installed, or the model
    fails to load.
    """
    config = search_config or {}
    if not config.get("rerank", True):
        return None
    spec = str(config.get("reranker") or "").strip()
    provider, _, model = spec.partition("::")
    provider, model = provider.strip(), model.strip()
    model_path = str(config.get("reranker_model_path") or "").strip()
    if provider == "llama-cpp":
        if not model_path:
            # Fall back to the host model cache populated by `wiki models ensure`
            # (so a global GGUF download works without per-vault config).
            from ..model_setup import models_cache_dir

            cached = models_cache_dir() / str(
                config.get("reranker_gguf_file") or consts.DEFAULT_RERANK_GGUF_FILE
            )
            if not (cached.exists() and cached.stat().st_size > 0):
                return None
            model_path = str(cached)
        elif not Path(model_path).exists():
            return None
        try:
            return LlamaCppReranker(model or "reranker", model_path)
        except Exception:
            return None  # llama-cpp missing / model load failure → degrade
    # Other reranker providers plug in here later.
    return None
