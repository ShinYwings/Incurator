from pathlib import Path
import subprocess

import pytest

from curator.commands import core


def test_init_installs_complete_plugin_only_after_successful_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "plugin"
    source.mkdir()
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        assert kwargs["cwd"] == str(source)
        assert kwargs["check"]
        if args[0] == "npm":
            assert kwargs["env"]["OBSIDIAN_PLUGIN_DIR"] == ""

    monkeypatch.setattr(subprocess, "run", run)
    dest = tmp_path / "vault" / ".obsidian" / "plugins" / "incurator-obsidian-agent"
    core._install_plugin(source, dest)
    assert calls == [["npm", "install"], ["npm", "run", "build"],
                     ["node", "install-native.cjs", str(source), str(dest)]]

    def fail(args, **kwargs):
        assert args[0] == "npm"
        raise subprocess.CalledProcessError(1, args)

    monkeypatch.setattr(subprocess, "run", fail)
    core._install_plugin(source, dest)
    assert not dest.exists()


def test_init_ignores_unrelated_plugin_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from unittest.mock import Mock
    from typer.testing import CliRunner
    from curator.cli import app

    source = tmp_path / "plugin"
    source.mkdir()
    install = Mock()
    monkeypatch.setattr(core, "_PLUGIN_SOURCE", source)
    monkeypatch.setattr(core, "_install_plugin", install)
    result = CliRunner().invoke(app, ["init", str(tmp_path / "vault"), "--no-interactive"])
    assert result.exit_code == 0, result.output
    install.assert_not_called()
