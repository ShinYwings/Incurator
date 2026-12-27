"""Seed a complete diagnostic for tests that publish an artifact reference."""

from pathlib import Path

from curator import db


def saved_run(path: Path) -> str:
    trace = db.record_prompt_run(path, prompt_id="fixture", prompt_version="v1",
                                 family="test", input_hash="fixture")
    db.finish_prompt_run(path, trace, output_hash="result")
    return trace
