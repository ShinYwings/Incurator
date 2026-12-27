import { constants, promises as fs } from "node:fs";
import { isAbsolute } from "node:path";

/** Verified fs-native-extensions 1.4.0 surface; the installer owns resolution. */
export interface SessionLockNative {
  tryLock(fd: number, offset?: number, length?: number): boolean;
  unlock(fd: number, offset?: number, length?: number): void;
}

export interface SessionLockOptions {
  loadNative: () => SessionLockNative | Promise<SessionLockNative>;
  pollMs?: number;
}

/** Serialize a full session commit. Never nest this non-reentrant lock. */
export async function withSessionLock<T>(
  lockPath: string,
  action: () => Promise<T>,
  options: SessionLockOptions,
): Promise<T> {
  if (!isAbsolute(lockPath)) throw new Error("Session lock path must be absolute");
  const pollMs = options.pollMs ?? 25;
  if (!Number.isFinite(pollMs) || pollMs <= 0) throw new Error("Invalid lock polling interval");
  const native = await options.loadNative();
  // Stable files in a trusted machine-local parent are never replaced/unlinked.
  // POSIX O_NOFOLLOW closes the final-component symlink race; identity checks
  // also reject Windows reparse points and files replaced during opening.
  try {
    if (!(await fs.lstat(lockPath)).isFile()) throw new Error("Session lock must be a regular file");
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code !== "ENOENT") throw error;
  }
  const handle = await fs.open(lockPath, constants.O_RDWR | constants.O_CREAT | (constants.O_NOFOLLOW ?? 0), 0o600);
  let acquired = false;
  try {
    const [opened, named] = await Promise.all([handle.stat(), fs.lstat(lockPath)]);
    if (!opened.isFile() || !named.isFile() || opened.dev !== named.dev || opened.ino !== named.ino) {
      throw new Error("Session lock identity changed");
    }
    // libuv opens descriptors close-on-exec. Only tryLock is synchronous;
    // contention yields the event loop, so a paused writer never freezes UI.
    while (!native.tryLock(handle.fd, 0, 0)) {
      await new Promise<void>(resolve => setTimeout(resolve, pollMs));
    }
    acquired = true;
    return await action();
  } finally {
    try {
      if (acquired) native.unlock(handle.fd, 0, 0);
    } finally {
      await handle.close();
    }
  }
}
