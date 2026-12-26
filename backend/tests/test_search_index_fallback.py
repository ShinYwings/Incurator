"""Native `update_index` rebuild + embedding degradation."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from curator import config as cfg
from curator import db
from curator import search
from curator.retrieval import providers


class _FakeEmbedder:
    provider = "test"
    model = "embed"
    dim = 2

    @property
    def fingerprint(self) -> str:
        return f"{self.provider}::{self.model}::{self.dim}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text)), 1.0] for text in texts]


class SearchIndexFallbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.paths = cfg.WikiPaths(self.root)
        self.paths.internal.mkdir(parents=True, exist_ok=True)
        db.init_db(self.paths.state_db)
        # Authoritative row the materializer projects into the search corpus.
        with db.connect(self.paths.state_db) as conn:
            source_id = int(
                conn.execute(
                    "INSERT INTO sources "
                    "(relpath, content_hash, file_type, bytes, added_at) VALUES "
                    "('04_Resources/residual.md', 'residual-source', 'md', 1, "
                    "'2026-01-01T00:00:00.000000Z')"
                ).lastrowid
            )
        unit_id = db.upsert_knowledge_unit(
            self.paths.state_db, unit_type="fact",
            canonical_name="Residual learning",
            statement="residual connections ease optimization",
            source_span_ids=[],
            source_id=source_id,
        )
        db.set_unit_support_status(self.paths.state_db, unit_id, "verified")
        # Served units belong to an authoritative compiler generation (§26.3).
        gen = db.create_compiler_generation(
            self.paths.state_db,
            prompt_contract_version="v2",
            source_id=source_id,
        )
        db.publish_compiler_generation(self.paths.state_db, gen)
        with db.connect(self.paths.state_db) as conn:
            conn.execute(
                "UPDATE knowledge_units SET generation_id = ? WHERE id = ?", (gen, unit_id))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rebuild_without_embed_succeeds_and_is_fts_only(self) -> None:
        result = search.update_index(self.paths, embed=False)
        self.assertTrue(result.updated)
        self.assertFalse(result.embedded)
        # FTS5 lexical search works with no embedder
        hits = db.fts_search(self.paths.state_db, "residual")
        self.assertTrue(hits)

    def test_embed_degrades_when_embedder_unavailable(self) -> None:
        # When no embedder is configured, embedding must degrade to FTS5-only
        # rather than raise — search still works lexically.
        with patch.object(providers, "build_embedder", return_value=None):
            result = search.update_index(self.paths, embed=True)

        self.assertTrue(result.updated)
        self.assertFalse(result.embedded)
        self.assertTrue(result.degraded)
        self.assertIn("FTS5-only", result.warning)

    def test_embed_unloads_configured_ollama_before_llama_cpp(self) -> None:
        config = cfg.DEFAULT_CONFIG.copy()
        config["llm"] = {
            **cfg.DEFAULT_CONFIG["llm"],
            "primary": "ollama::qwen2.5:7b",
        }
        config["search"] = {
            **cfg.DEFAULT_CONFIG["search"],
            "embedding": "llama-cpp::qwen3-embedding-0.6b",
        }
        with (
            patch.object(cfg, "load_config", return_value=config),
            patch("curator.model_setup.unload_configured_ollama_models") as unload,
            patch.object(providers, "build_embedder", return_value=None),
        ):
            search.update_index(self.paths, embed=True)

        unload.assert_called_once_with(config)

    def test_embed_skips_model_load_when_embeddings_are_current(self) -> None:
        config = cfg.DEFAULT_CONFIG.copy()
        config["search"] = {
            **cfg.DEFAULT_CONFIG["search"],
            "embedding": "test::embed",
        }
        with (
            patch.object(cfg, "load_config", return_value=config),
            patch.object(providers, "build_embedder", return_value=_FakeEmbedder()) as build,
            patch.object(providers, "embedding_identity_available", return_value=True),
        ):
            first = search.update_index(self.paths, embed=True)
        self.assertTrue(first.embedded)
        self.assertEqual(build.call_count, 1)

        with (
            patch.object(cfg, "load_config", return_value=config),
            patch.object(providers, "embedding_identity_available", return_value=True),
            patch.object(
                providers,
                "build_embedder",
                side_effect=AssertionError("embedder should not load"),
            ),
        ):
            second = search.update_index(self.paths, embed=True)

        self.assertTrue(second.embedded)
        self.assertFalse(second.degraded)

    def test_embed_reuse_degrades_when_configured_embedder_is_unavailable(self) -> None:
        config = cfg.DEFAULT_CONFIG.copy()
        config["search"] = {
            **cfg.DEFAULT_CONFIG["search"],
            "embedding": "llama-cpp::qwen3-embedding-0.6b",
            "embedding_model_path": "/missing/embed.gguf",
        }
        search.update_index(self.paths, embed=False)
        with db.connect(self.paths.state_db) as conn:
            chunks = conn.execute(
                "SELECT c.chunk_id, c.input_hash, d.dependency_hash FROM search_chunks c "
                "JOIN search_documents d ON d.doc_id=c.doc_id"
            ).fetchall()
        self.assertTrue(chunks)
        for row in chunks:
            db.upsert_search_embedding(
                self.paths.state_db,
                chunk_id=row["chunk_id"],
                provider="llama-cpp",
                model="qwen3-embedding-0.6b",
                dim=2,
                vector=b"00000000",
                input_hash=row["input_hash"],
                dependency_hash=row["dependency_hash"],
            )

        with patch.object(cfg, "load_config", return_value=config):
            result = search.update_index(self.paths, embed=True)

        self.assertTrue(result.updated)
        self.assertFalse(result.embedded)
        self.assertTrue(result.degraded)
        self.assertIn("FTS5-only", result.warning)


if __name__ == "__main__":
    unittest.main()
