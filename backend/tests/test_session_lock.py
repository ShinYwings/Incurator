"""Real process exclusion and fail-closed session lock boundaries."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from curator.session_lock import locked_session


def test_release_after_exception_and_stable_inode(tmp_path: Path) -> None:
    path = tmp_path / "sessions.lock"
    with pytest.raises(ValueError), locked_session(path):
        raise ValueError("save failed")
    inode = path.stat().st_ino
    with locked_session(path):
        assert path.stat().st_ino == inode


def test_symlink_and_relative_path_refused(tmp_path: Path) -> None:
    target = tmp_path / "target"
    target.touch()
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises((OSError, ValueError)), locked_session(link):
        pytest.fail("symlink acquired")
    with pytest.raises(ValueError), locked_session(Path("relative.lock")):
        pytest.fail("relative path acquired")


def test_real_process_exclusion_and_death_release(tmp_path: Path) -> None:
    path = tmp_path / "sessions.lock"
    holder = subprocess.Popen(
        [sys.executable, "-c", "import sys,time; from pathlib import Path; "
         "from curator.session_lock import locked_session; "
         "\nwith locked_session(Path(sys.argv[1])):\n print('ready',flush=True); time.sleep(30)",
         str(path)], stdout=subprocess.PIPE, text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "ready"
        from curator.session_lock import _try_lock
        fd = os.open(path, os.O_RDWR)
        try:
            assert not _try_lock(fd)
            holder.kill()
            holder.wait(timeout=5)
            assert _try_lock(fd)
        finally:
            os.close(fd)
    finally:
        if holder.poll() is None:
            holder.kill()
        holder.wait(timeout=5)


@pytest.mark.skipif(not os.environ.get("SESSION_LOCK_NATIVE_MODULE"), reason="requires shipped native binding")
def test_native_node_python_contention_and_crash_release(tmp_path: Path) -> None:
    """Set SESSION_LOCK_NATIVE_MODULE to an installed 1.4.0 absolute directory."""
    module = os.environ["SESSION_LOCK_NATIVE_MODULE"]
    path = tmp_path / "session.lock"
    probe = (
        "const fs=require('fs'),n=require(process.argv[1]);"
        "const fd=fs.openSync(process.argv[2],'a+');"
        "const ok=n.tryLock(fd,0,0);console.log(ok?'acquired':'busy');"
        "if(ok)n.unlock(fd,0,0);fs.closeSync(fd);"
    )
    with locked_session(path):
        result = subprocess.run(["node", "-e", probe, module, str(path)],
                                capture_output=True, text=True, check=True, timeout=10, cwd="/")
        assert result.stdout.strip() == "busy"
    result = subprocess.run(["node", "-e", probe, module, str(path)],
                            capture_output=True, text=True, check=True, timeout=10, cwd="/")
    assert result.stdout.strip() == "acquired"
    holder = subprocess.Popen([
        "node", "-e", "const fs=require('fs'),n=require(process.argv[1]);"
        "const fd=fs.openSync(process.argv[2],'a+');"
        "if(!n.tryLock(fd,0,0))process.exit(2);"
        "console.log('ready');setInterval(()=>{},1000);", module, str(path),
    ], stdout=subprocess.PIPE, text=True, cwd="/")
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "ready"
        from curator.session_lock import _try_lock
        fd = os.open(path, os.O_RDWR)
        try:
            assert not _try_lock(fd)
            holder.kill()
            holder.wait(timeout=5)
            assert _try_lock(fd)
        finally:
            os.close(fd)
    finally:
        if holder.poll() is None:
            holder.kill()
        holder.wait(timeout=5)
