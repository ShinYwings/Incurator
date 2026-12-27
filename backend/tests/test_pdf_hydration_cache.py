"""Exercise repeated source hydration with real paths and a counted PDF decoder."""

import os
from unittest.mock import Mock

import pytest

from curator import config, db, file_access, parsers
from curator.parsers import pdf
from curator.pipeline import compile as compiler, source_spans


def _decode(path):
    text = path.read_text(encoding="utf-8")
    return parsers.ParsedDocument(path, "pdf", "Paper", text, "", path.stat().st_size)


@pytest.fixture
def decoder(monkeypatch):
    reader = Mock(side_effect=_decode)
    monkeypatch.setattr(pdf, "parse", reader)
    return reader


def _point(stub, target):
    stub.write_text(f"---\ntype: reference\ntarget_path: {target.as_posix()}\n---\n", encoding="utf-8")


def test_hydration_rechecks_bytes_access_and_deletion(tmp_path, decoder, monkeypatch):
    paths = config.WikiPaths(tmp_path)
    path = tmp_path / "paper.pdf"
    content = "proof " * 50 + "A"
    path.write_text(content, encoding="utf-8")
    db.init_db(paths.state_db)
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
            "VALUES ('paper.pdf', 'h', 'pdf', ?, datetime('now'))", (len(content),),
        )
    spans = source_spans.spans_from_sections([{"text": content}])
    ids = source_spans.store_source_spans(paths.state_db, 1, path.name, spans)
    assert compiler.hydrate_span_text(paths.state_db, ids[0]) == content
    assert compiler.hydrate_spans(paths.state_db, ids) == {ids[0]: content}
    assert decoder.call_count == 1

    with monkeypatch.context() as denied:
        denied.setattr(file_access, "probe", lambda _: file_access.Reachability.DENIED)
        assert compiler.hydrate_spans(paths.state_db, ids) == {}
    stat = path.stat()
    path.write_text(content[:-1] + "B", encoding="utf-8")
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    assert compiler.hydrate_spans(paths.state_db, ids) == {}
    assert decoder.call_count == 2
    path.unlink()
    with pytest.raises(compiler.SpanTextUnavailable):
        compiler.hydrate_span_text(paths.state_db, ids[0])


@pytest.mark.parametrize("retarget", [True, False])
def test_unstable_pdf_during_parse_cannot_supply_evidence(tmp_path, decoder, retarget):
    paths = config.WikiPaths(tmp_path)
    stub, first, second = [tmp_path / p for p in ("ref.md", "first.pdf", "second.pdf")]
    first.write_text("first", encoding="utf-8")
    second.write_text("other", encoding="utf-8")
    _point(stub, first)

    def change_source(path):
        parsed = _decode(path)
        if retarget:
            _point(stub, second)
        else:
            first.write_text("other", encoding="utf-8")
        return parsed

    decoder.side_effect = change_source
    with pytest.raises(compiler.SpanTextUnavailable):
        compiler._reparse_hash_index(paths, stub.name)
    decoder.side_effect = _decode
    assert list(compiler._reparse_hash_index(paths, stub.name).values()) == ["other"]


def test_pdf_sweeps_are_bounded_and_reference_specific(tmp_path, decoder):
    paths = config.WikiPaths(tmp_path)
    files = [tmp_path / f"{i}.pdf" for i in range(9)]
    for file in files:
        file.write_text("identical", encoding="utf-8")
    for _ in range(26):
        for file in files[:7]:
            compiler._reparse_hash_index(paths, file.name)
    assert decoder.call_count == 7
    for file in files[7:] + [files[0]]:
        compiler._reparse_hash_index(paths, file.name)
    assert decoder.call_count == 10
    for vault in ("one", "two"):
        root = tmp_path / vault
        root.mkdir()
        stub = root / "ref.md"
        _point(stub, files[0])
        compiler._reparse_hash_index(config.WikiPaths(root), stub.name)
    assert decoder.call_count == 12


@pytest.fixture
def configured_pdf(tmp_path):
    paths = config.WikiPaths(tmp_path)
    paths.config_file.parent.mkdir(parents=True, exist_ok=True)
    paths.config_file.write_text("version: 2")
    paper = tmp_path / "sensitive.pdf"
    paper.write_text("original  content")
    return paths, paper


def test_fresh_process_uses_only_verified_pdf_map(configured_pdf, decoder):
    paths, paper = configured_pdf
    expected = compiler._reparse_hash_index(paths, paper.name)
    compiler._pdf_span_index.cache_clear()
    assert compiler._reparse_hash_index(paths, paper.name) == expected
    assert decoder.call_count == 1
    files = list((paths.pdf_pages / "spans").glob("*.json"))
    assert len(files) == 1 and "sensitive" not in str(files[0].name)
    assert files[0].stat().st_mode & 0o077 == 0
    for damaged in (b"{}", b"broken", files[0].read_bytes().replace(b"original", b"modified")):
        compiler._pdf_span_index.cache_clear()
        files[0].write_bytes(damaged)
        assert compiler._reparse_hash_index(paths, paper.name) == expected
    assert decoder.call_count == 4
    compiler._pdf_span_index.cache_clear()
    paper.write_text("modified  content")
    assert compiler._reparse_hash_index(paths, paper.name) != expected
    assert decoder.call_count == 5
    assert list(files[0].parent.glob("*.json")) == files


def test_pdf_edit_during_disk_hit_rejects_old_map(configured_pdf, decoder, monkeypatch):
    paths, paper = configured_pdf
    original = compiler._reparse_hash_index(paths, paper.name)
    compiler._pdf_span_index.cache_clear()
    read = compiler._read_pdf_map

    def edit_during_read(cache, identity):
        index = read(cache, identity)
        assert index == original
        paper.write_text("modified  content")
        return index

    with monkeypatch.context() as m:
        m.setattr(compiler, "_read_pdf_map", edit_during_read)
        with pytest.raises(compiler.SpanTextUnavailable):
            compiler._reparse_hash_index(paths, paper.name)
    assert decoder.call_count == 1
    assert list(compiler._reparse_hash_index(paths, paper.name).values()) == ["modified  content"]


@pytest.mark.parametrize("version", [PermissionError(), KeyError(), None, "", "invalid"])
def test_unavailable_parser_version_bypasses_both_caches(configured_pdf, decoder, monkeypatch, version):
    paths, paper = configured_pdf
    original = compiler._reparse_hash_index(paths, paper.name)
    cache = next((paths.pdf_pages / "spans").glob("*.json"))
    data = cache.read_bytes()
    bad = Mock(side_effect=version) if isinstance(version, Exception) else Mock(return_value=version)
    with monkeypatch.context() as m:
        m.setattr(compiler.metadata, "version", bad)
        assert compiler._reparse_hash_index(paths, paper.name) == original
        compiler._pdf_span_index.cache_clear()
        assert compiler._reparse_hash_index(paths, paper.name) == original
    assert decoder.call_count == 3
    assert cache.read_bytes() == data


def test_parser_upgrade_invalidates_both_caches(configured_pdf, decoder, monkeypatch):
    paths, paper = configured_pdf
    compiler._reparse_hash_index(paths, paper.name)
    monkeypatch.setattr(compiler.metadata, "version", lambda _: "99.9")
    compiler._reparse_hash_index(paths, paper.name)
    assert decoder.call_count == 2
    compiler._pdf_span_index.cache_clear()
    compiler._reparse_hash_index(paths, paper.name)
    assert decoder.call_count == 2
