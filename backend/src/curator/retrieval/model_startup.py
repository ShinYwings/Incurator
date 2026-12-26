"""Overlap weight loading with external term extraction in a single-use CLI."""

from __future__ import annotations

import logging
import platform
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from .. import constants as consts
from .. import model_setup
from . import providers

_Pair = tuple[providers.Embedder | None, providers.Reranker | None]


def _apple_silicon() -> bool:
    return platform.system() == "Darwin" and platform.machine() == "arm64"


def _identity(config: dict) -> tuple | None:
    # Never allocate ahead of the existing Ollama memory guard. Custom
    # providers and user-supplied GGUFs keep their ordinary loading order.
    llm = config.get("llm") or {}
    search = config.get("search") or {}
    if (str(llm.get("primary", "")).partition("::")[0] not in
            (consts.BACKEND_CODEX_CLI, consts.BACKEND_ANTIGRAVITY_CLI)
            or llm.get("fallback") or model_setup._configured_ollama_models(config)
            or not search.get("rerank", True)
            or search.get("embedding_dim", consts.DEFAULT_EMBED_DIM) != consts.DEFAULT_EMBED_DIM):
        return None
    stamps = []
    for key, model, repo, filename in (
        ("embedding", consts.DEFAULT_EMBED_MODEL, consts.DEFAULT_EMBED_GGUF_REPO, consts.DEFAULT_EMBED_GGUF_FILE),
        ("reranker", consts.DEFAULT_RERANK_MODEL, consts.DEFAULT_RERANK_GGUF_REPO, consts.DEFAULT_RERANK_GGUF_FILE),
    ):
        # Downloads from different repositories can share a cache filename.
        if (search.get(f"{key}_gguf_repo") or repo) != repo or search.get(key) != f"llama-cpp::{model}":
            return None
        default = model_setup.models_cache_dir() / filename
        configured = search.get(f"{key}_model_path") or (
            default.parent / str(search.get(f"{key}_gguf_file") or filename)
        )
        if Path(str(configured)) != default:
            return None
        try:
            info = default.stat()
        except OSError:
            return None
        if not info.st_size or not default.is_file():
            return None
        stamps.append((default, info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns))
    return tuple(stamps)


def _load(search: dict) -> _Pair:
    # llama.cpp initialization is process-wide. Construct serially on one
    # worker. No DB connection, prompt, source text or inference goes here.
    return providers.build_embedder(search), providers.build_reranker(search)


@dataclass
class _Command:
    pool: ThreadPoolExecutor
    identity: tuple | None = None
    pending: Future[_Pair] | None = None
    confirmed: bool = False
    read_ahead: bool = False


_command: ContextVar[_Command | None] = ContextVar("plugin_model_startup", default=None)


@contextmanager
def plugin_command():
    # Native startup temporarily redirects stdout/stderr. Join even on a
    # classifier veto or exception before the CLI serializes its response.
    with ThreadPoolExecutor(max_workers=1) as pool:
        token = _command.set(_Command(pool))
        try:
            yield
        finally:
            _command.reset(token)


def begin(config: dict) -> None:
    state = _command.get()
    if state is None or state.pending is not None or not _apple_silicon():
        return
    state.identity = _identity(config)
    if state.identity is not None:
        # Thread exhaustion must not prevent classification. No future
        # means the ordinary factories run only after a positive verdict.
        try:
            state.pending = state.pool.submit(_load, dict(config["search"]))
        except RuntimeError:
            state.pending = None


def confirm_knowledge() -> None:
    # Normal retrieval accepts unclassified fallback terms. The additional
    # disk read requires an affirmative verdict from the classifier itself.
    state = _command.get()
    if state is not None:
        state.confirmed = True


def take(config: dict) -> _Pair | None:
    # A deployment or settings edit may have raced the remote classifier.
    # Consume at most once, and retry ordinary setup on incomplete loading.
    state = _command.get()
    if state is None or state.pending is None:
        return None
    pending, state.pending = state.pending, None
    try:
        pair = pending.result()
    except Exception as exc:
        logging.getLogger(__name__).warning("Model preparation failed (%s), loading normally", type(exc).__name__)
        return None
    if pair[0] is None or pair[1] is None or state.identity != _identity(config):
        return None
    # Only an admitted search using the validated pair can warm index pages.
    state.read_ahead = state.confirmed
    return pair


def claim_read_ahead() -> bool:
    # Consume on the caller before dispatch. Expansion, HyDE and retries
    # share one command and must never scan the file a second time.
    state = _command.get()
    if state is None or not state.read_ahead:
        return False
    state.read_ahead = False
    return True
