"""Verify the full source passage independently of stale preview locations."""

from pathlib import Path

import pytest

from curator import config as cfg
from curator import db, ingest_raw, parsers
from curator.pipeline import compile as compiler
from curator.pipeline import source_spans as spans
from curator.retrieval import materializer


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    paths = cfg.WikiPaths(tmp_path)
    db.init_db(paths.state_db)
    monkeypatch.setattr(compiler, "_paths_from_state_db", lambda _: paths)
    return paths


def _register(vault, note: Path):
    parsed = parsers.parse(note)
    with db.connect(vault.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES (?, ?, 'md', 1, 'now')", (note.name, parsed.content_hash),
        )
    return parsed


def _check(vault, sid, expected):
    # Single-span verification and index hydration must agree on exact text.
    result = compiler.hydrate_spans(vault.state_db, [sid])
    if expected is None:
        assert not result
        with pytest.raises(compiler.SpanTextUnavailable):
            compiler.hydrate_span_text(vault.state_db, sid)
    else:
        assert result == {sid: expected}
        assert compiler.hydrate_span_text(vault.state_db, sid) == expected
        materializer.materialize_search_documents(vault.state_db)
        with db.connect(vault.state_db) as conn:
            assert conn.execute(
                "SELECT body FROM search_documents WHERE record_id=?", (sid,)
            ).fetchone()[0] == expected


@pytest.mark.parametrize("fault", ["", "changed", "ambiguous", "other_owner", "heading"])
def test_moved_paragraph_requires_unique_ownership_and_structure(vault, fault):
    note = vault.root / "New.md"
    paragraph = "Full explanation of a difficult proof. " * 9 + "Last term."
    note.write_text("# Example\n\n" + paragraph + ("\n\n" + paragraph if fault == "ambiguous" else ""))
    parsed = _register(vault, note)
    records = spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    sid = spans.store_source_spans(vault.state_db, 1, "Old.md", records)[0]
    if fault == "changed":
        note.write_text(note.read_text() + "\n\nOther edit.")
    if fault == "other_owner":
        (vault.root / "Old.md").write_text(note.read_text())
    if fault == "heading":
        with db.connect(vault.state_db) as conn:
            conn.execute("UPDATE source_spans SET section_title='Other'")
    _check(vault, sid, None if fault else paragraph)
    assert db.get_source_spans_by_ids(vault.state_db, [sid])[0]["relpath"] == "Old.md"


@pytest.mark.parametrize("fault", ["", "duplicate", "drift", "prefix", "symlink", "reference", "loss", "raw"])
def test_changed_parser_boundaries_require_exact_code_in_unchanged_local_note(vault, fault):
    # The newer parser sees the surrounding fence. Recover a previous block
    # only if the complete hash in the parser’s text domain and file agree.
    block = "    y = x * x\n    # sample\n" * 12 + "    return y"
    block = block.strip()
    note = vault.root / "Kernel.md"
    body = block + ("\n\n" + block if fault == "duplicate" else "")
    note.write_text("# Kernel\n\n```python\n\n" + body + "\n\n```")
    parsed = _register(vault, note)
    # Ingest hashes parser output, including its whitespace normalization.
    # An unnormalized block cannot be substituted under a different hash.
    if fault != "raw":
        block = parsed.text.split("\n\n")[2]
    sid = db.upsert_source_span(
        vault.state_db, source_id=1, relpath=note.name, span_type="code",
        content_hash=spans._hash(block + ("!" if fault == "prefix" else "")),
        text_preview=" ".join(block.split())[:200], section_title="Kernel",
        metadata={"loss": {"verdict": "image_only"}} if fault == "loss" else None,
    )
    if fault == "drift":
        note.write_text(note.read_text() + "\n\nChanged.")
    if fault == "symlink":
        target = note.rename(vault.root / "Other.md")
        note.symlink_to(target)
    if fault == "reference":
        with db.connect(vault.state_db) as conn:
            conn.execute("UPDATE sources SET is_reference=1")
    _check(vault, sid, None if fault else block)


@pytest.mark.parametrize("size", [1, 22])
def test_relocation_follows_verified_text_even_for_indirect_citations(vault, size):
    from curator import context_service
    from curator.retrieval import evidence
    from curator.retrieval.models import QueryRequest

    note = vault.root / "New.md"
    body = ("Current passage. " * size).strip()
    note.write_text("# Example\n\n" + body)
    parsed = _register(vault, note)
    records = spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    sid = spans.store_source_spans(vault.state_db, 1, "Old.md", records)[0]
    _check(vault, sid, body)
    item = evidence.build_evidence(
        vault, QueryRequest(question="Example", source_key="New.md"), "source-section"
    ).items[0]
    indirect = context_service._locator_map(vault.state_db, [item])[sid]
    doc = db.get_search_document(vault.state_db, f"DOC-source_span-{sid}")
    assert item.locator.relpath == indirect.relpath == note.name
    assert item.locator.heading == indirect.heading == "Example"
    assert doc["provenance"]["relpath"] == note.name
    from dataclasses import replace

    from curator import curate_yml
    from curator.retrieval import literal

    link = "[[New#Example]]"
    policy = replace(curate_yml.compile_curate_policy(curate_yml.CurateSpec(project="Workspace")), source_exclude=("Old.md",))
    assert [m.span_id for m in literal.source_matches(vault.state_db, link, link, None, [])] == [sid]
    assert not literal.source_matches(vault.state_db, link, link, policy, [])
    (vault.root / "Old.md").write_text(note.read_text())
    assert not literal.source_matches(vault.state_db, link, link, None, [])
    # A view of the new path is not a grant to cross a workspace boundary.
    assert evidence._span_relpaths(vault.state_db, [sid]) == {}


@pytest.mark.parametrize("fenced", [True, False])
def test_legacy_section_respects_current_code_fence_and_has_no_guessed_heading(vault, fenced, monkeypatch):
    import sqlite3

    connect = sqlite3.connect

    def without_json(*args, **kwargs):
        conn = connect(*args, **kwargs)
        conn.set_authorizer(lambda op, _, name, *_rest: (
            sqlite3.SQLITE_DENY if op == sqlite3.SQLITE_FUNCTION and (name or "").startswith("json")
            else sqlite3.SQLITE_OK
        ))
        return conn

    monkeypatch.setattr(sqlite3, "connect", without_json)
    from curator import context_service
    from curator.retrieval import evidence, literal

    note = vault.root / "Example.md"
    formula = "$$gradient = alpha + beta$$"
    block = ("The demonstration follows here. " * 14) + formula
    text = "```text\n\n" + block + "\n\n```" if fenced else block
    note.write_text("# Current\n\n" + text)
    _register(vault, note)
    sid = db.upsert_source_span(
        vault.state_db, source_id=1, relpath=note.name, span_type="heading_section",
        content_hash=spans._hash(block), text_preview=block[:200], section_title="Old title",
        toc_id="old-section",
    )
    _check(vault, sid, block)
    stale = "[[Example#Old title]]"
    assert not literal.source_matches(vault.state_db, stale, stale, None, [])
    assert not literal.source_matches(vault.state_db, stale + " " + formula, formula, None, [])
    assert bool(literal.source_matches(vault.state_db, formula, formula, None, [])) != fenced
    item = evidence._span_items(vault.state_db, [sid])[0]
    indirect = context_service._locator_map(vault.state_db, [item])[sid]
    for location in (item.locator, indirect):
        assert location.locator_status == "fallback_file"
        assert location.heading is None and location.toc_id is None
    doc = db.get_search_document(vault.state_db, f"DOC-source_span-{sid}")
    assert doc["provenance"]["span_type"] == ("code" if fenced else "heading_section")
    assert db.get_source_spans_by_ids(vault.state_db, [sid])[0]["span_type"] == "heading_section"


@pytest.mark.parametrize("spelling", ["current", "historical", "samefile"])
def test_unicode_spelling_preserves_exact_content_and_identity(vault, monkeypatch, spelling):
    import unicodedata

    current = vault.root / "기하학.md"
    historical = current.with_name(unicodedata.normalize("NFD", current.name))
    target = historical if spelling == "historical" else current
    text = "Stable paragraph " * 18 + "distinctive ending."
    target.write_text("# Proof\n\n" + text)
    parsed = parsers.parse(target)
    with db.connect(vault.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES (?, ?, 'md', 1, 'now')", (current.name, parsed.content_hash),
        )
    if spelling == "samefile" and not historical.exists():
        historical.hardlink_to(current)
    records = spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    sid = spans.store_source_spans(vault.state_db, 1, historical.name, records)[0]
    original = db.get_source_spans_by_ids(vault.state_db, [sid])[0]

    # A decomposed name may resolve even on a case-sensitive Mac volume.
    # Emulate a missing alternate directory entry, keeping the real parser.
    if spelling != "samefile":
        absent = historical if target == current else current
        stat = Path.stat

        def exact_stat(path, *args, **kwargs):
            if path == absent:
                raise FileNotFoundError(path)
            return stat(path, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", exact_stat)
    calls = []
    reparse = compiler._reparse_hash_index

    def exact_reparse(paths, name):
        calls.append(name)
        if name != target.name:
            raise FileNotFoundError(name)
        return reparse(paths, name)

    monkeypatch.setattr(compiler, "_reparse_hash_index", exact_reparse)
    locations = {}
    assert compiler.hydrate_spans(vault.state_db, [sid], locations) == {sid: text}
    assert calls == [target.name]
    assert locations[sid]["relpath"] == target.name
    _check(vault, sid, text)
    doc = db.get_search_document(vault.state_db, f"DOC-source_span-{sid}")
    assert doc["provenance"]["relpath"] == target.name
    assert doc["dependency_hash"] == materializer._json_hash({
        k: original[k] for k in ("content_hash", "relpath", "start_char", "end_char")
    })
    assert db.get_source_spans_by_ids(vault.state_db, [sid])[0] == original


@pytest.mark.parametrize("fault", ["different_files", "duplicate_owner", "symlink", "drift"])
def test_unicode_spelling_cannot_borrow_a_matching_paragraph(vault, monkeypatch, fault):
    import unicodedata

    note = vault.root / "기하학.md"
    alias = note.with_name(unicodedata.normalize("NFD", note.name))
    note.write_text("# Proof\n\n" + "Original paragraph. " * 15)
    parsed = _register(vault, note)
    records = spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    sid = spans.store_source_spans(vault.state_db, 1, alias.name, records)[0]
    if fault == "different_files":
        # Linux can hold two files, even two byte-identical copies. Simulate
        # the second inode when testing on a normalisation-insensitive volume.
        if not alias.exists():
            alias.write_bytes(note.read_bytes())
        else:
            other = vault.root / "other.md"
            other.write_bytes(note.read_bytes())
            stat = Path.stat
            monkeypatch.setattr(Path, "stat", lambda path, *a, **kw: stat(
                other if path == alias else path, *a, **kw
            ))
    elif fault == "duplicate_owner":
        with db.connect(vault.state_db) as conn:
            conn.execute(
                "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
                "VALUES (?, ?, 'md', 1, 'now')", (alias.name, parsed.content_hash),
            )
    elif fault == "symlink":
        note.symlink_to(note.rename(vault.root / "other.md"))
    else:
        note.write_text("# Proof\n\nDifferent.")
    _check(vault, sid, None)
    locations = {}
    assert not compiler.hydrate_spans(vault.state_db, [sid], locations)
    assert sid not in locations


def test_unicode_alias_keeps_legacy_block_fallback_file_only(vault, monkeypatch):
    import unicodedata

    note = vault.root / "기하학.md"
    stored = unicodedata.normalize("NFD", note.name)
    block = ("The original section boundary was different. " * 10).strip()
    note.write_text("# Current\n\n" + block + "\n\nAdditional content.")
    _register(vault, note)
    sid = db.upsert_source_span(
        vault.state_db, source_id=1, relpath=stored, span_type="heading_section",
        content_hash=spans._hash(block), text_preview=block[:200], section_title="Old title",
    )
    # Stand in for a parser whose section boundary has changed, and for a
    # host where opening the historical spelling fails before parsing.
    def changed_sections(paths, path):
        if path != note.name:
            raise FileNotFoundError(path)
        return {}

    monkeypatch.setattr(compiler, "_reparse_hash_index", changed_sections)
    _check(vault, sid, block)
    doc = db.get_search_document(vault.state_db, f"DOC-source_span-{sid}")
    assert doc["title"] == doc["provenance"]["relpath"] == note.name
    assert doc["provenance"]["file_only"] is True
