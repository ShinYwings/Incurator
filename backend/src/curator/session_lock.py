"""Shared Python/Node kernel lock for local session commits."""

from __future__ import annotations

import ctypes
import errno
import os
import stat
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def _windows_lock(fd: int, *, release: bool = False) -> bool:
    import msvcrt
    from ctypes import wintypes

    # OVERLAPPED uses pointer-sized Internal fields and a zero byte offset.
    class Overlapped(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
            ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE),
        ]

    kernel = getattr(ctypes, "WinDLL")("kernel32", use_last_error=True)
    operation = kernel.UnlockFileEx if release else kernel.LockFileEx
    operation.restype = wintypes.BOOL
    operation.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    if not release:
        operation.argtypes += [wintypes.DWORD]
    operation.argtypes += [wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(Overlapped)]
    overlap = Overlapped()
    handle = getattr(msvcrt, "get_osfhandle")(fd)
    args = [handle, 0] if release else [handle, 3, 0]
    if operation(*args, 0xFFFFFFFF, 0xFFFFFFFF, ctypes.byref(overlap)):
        return True
    error = getattr(ctypes, "get_last_error")()
    if not release and error == 33:  # ERROR_LOCK_VIOLATION is contention only.
        return False
    raise getattr(ctypes, "WinError")(error)


def _try_lock(fd: int, *, release: bool = False) -> bool:
    if sys.platform == "win32":
        return _windows_lock(fd, release=release)
    import fcntl

    try:
        if sys.platform == "darwin":
            fcntl.flock(fd, fcntl.LOCK_UN if release else fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif sys.platform.startswith("linux"):
            # Match the addon's native LP64 struct, including aligned padding.
            class Flock(ctypes.Structure):
                _fields_ = [
                    ("type", ctypes.c_short), ("whence", ctypes.c_short),
                    ("start", ctypes.c_int64), ("length", ctypes.c_int64),
                    ("pid", ctypes.c_int),
                ]

            if ctypes.sizeof(ctypes.c_void_p) != 8 or ctypes.sizeof(Flock) != 32 or [
                getattr(Flock, name).offset for name in ("type", "whence", "start", "length", "pid")
            ] != [0, 2, 8, 16, 24]:
                raise RuntimeError("Unsupported Linux session lock ABI")
            command = getattr(fcntl, "F_OFD_SETLK", None)
            if command is None:
                raise RuntimeError("Linux session locking requires F_OFD_SETLK")
            lock = Flock()
            lock.type = fcntl.F_UNLCK if release else fcntl.F_WRLCK
            lock.whence = os.SEEK_SET
            fcntl.fcntl(fd, command, bytes(lock))
        else:
            raise RuntimeError(f"Unsupported session lock platform: {sys.platform}")
    except OSError as exc:
        if not release and exc.errno in (errno.EACCES, errno.EAGAIN):
            return False
        raise
    return True


@contextmanager
def locked_session(path: Path) -> Iterator[None]:
    """Hold a stable exclusive lock; caller must not nest or fork while held."""
    if not path.is_absolute():
        raise ValueError("Session lock path must be absolute")
    # Do not resolve a symlink to its target. O_NOFOLLOW closes the final-path
    # race on POSIX; lstat/fstat also rejects Windows reparse replacements.
    try:
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("Session lock must be a regular file")
    except FileNotFoundError:
        pass
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_CLOEXEC", 0), 0o600)
    acquired = False
    try:
        os.set_inheritable(fd, False)
        opened, named = os.fstat(fd), path.lstat()
        if not stat.S_ISREG(opened.st_mode) or not stat.S_ISREG(named.st_mode) or (
            opened.st_dev, opened.st_ino
        ) != (named.st_dev, named.st_ino):
            raise ValueError("Session lock identity changed")
        while not _try_lock(fd):
            time.sleep(0.025)
        acquired = True
        yield
    finally:
        try:
            if acquired:
                _try_lock(fd, release=True)
        finally:
            os.close(fd)
