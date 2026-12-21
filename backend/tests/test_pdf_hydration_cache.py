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
