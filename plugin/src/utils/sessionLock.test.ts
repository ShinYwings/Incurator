import { mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createRequire } from "node:module";
import { afterEach, describe, expect, it, vi } from "vitest";
import { withSessionLock } from "./sessionLock";

const directories: string[] = [];
function fixture(): string {
  const dir = mkdtempSync(join(tmpdir(), "session-lock-test-"));
  directories.push(dir);
  return join(dir, "session.lock");
}
afterEach(() => directories.splice(0).forEach(d => rmSync(d, { recursive: true })));

describe("session writer lock", () => {
  it.skipIf(!process.env.SESSION_LOCK_NATIVE_MODULE)("serializes concurrent actions using the shipped native binding", async () => {
    const native = createRequire(import.meta.url)(process.env.SESSION_LOCK_NATIVE_MODULE!);
    const path = fixture();
    const order: string[] = [];
    let entered!: () => void;
    const ready = new Promise<void>(resolve => { entered = resolve; });
    let finish!: () => void;
    const hold = new Promise<void>(resolve => { finish = resolve; });
    const first = withSessionLock(path, async () => {
      order.push("first"); entered(); await hold; order.push("released");
    }, { loadNative: () => native });
    await ready;
    const second = withSessionLock(path, async () => { order.push("second"); }, { loadNative: () => native });
    await new Promise(resolve => setTimeout(resolve, 50));
    expect(order).toEqual(["first"]);
    finish();
    await Promise.all([first, second]);
    expect(order).toEqual(["first", "released", "second"]);
  });
  it("waits without blocking and releases when save throws", async () => {
    const native = { tryLock: vi.fn().mockReturnValueOnce(false).mockReturnValue(true), unlock: vi.fn() };
    let ticked = false;
    setTimeout(() => { ticked = true; }, 0);
    await expect(withSessionLock(fixture(), async () => {
      expect(ticked).toBe(true);
      throw new Error("save failed");
    }, { loadNative: () => native, pollMs: 5 })).rejects.toThrow("save failed");
    expect(native.unlock).toHaveBeenCalledOnce();
  });
  it("does not execute a write when the loader or lock fails", async () => {
    const action = vi.fn();
    await expect(withSessionLock(fixture(), action, { loadNative: () => { throw new Error("bad artifact"); } })).rejects.toThrow("bad artifact");
    const native = { tryLock: () => { throw new Error("bad fd"); }, unlock: vi.fn() };
    await expect(withSessionLock(fixture(), action, { loadNative: () => native })).rejects.toThrow("bad fd");
    expect(action).not.toHaveBeenCalled();
    expect(native.unlock).not.toHaveBeenCalled();
  });
  it("refuses symbolic links", async () => {
    const path = fixture();
    writeFileSync(path + ".target", "");
    symlinkSync(path + ".target", path);
    const action = vi.fn();
    await expect(withSessionLock(path, action, { loadNative: () => ({ tryLock: () => true, unlock: () => {} }) })).rejects.toThrow();
    expect(action).not.toHaveBeenCalled();
  });
});
