import { EventEmitter } from "events";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  backendCommandPolicy,
  collectBackendProcess,
} from "./backendProcess";

class FakeBackendProcess extends EventEmitter {
  stdout = new EventEmitter();
  stderr = new EventEmitter();
  kill = vi.fn(() => true);
}

afterEach(() => {
  vi.useRealTimers();
});

describe("backend process bounds", () => {
  it("terminates and settles a hung process after the bounded kill sequence", async () => {
    vi.useFakeTimers();
    const child = new FakeBackendProcess();
    const resultPromise = collectBackendProcess(child as never, {
      timeoutMs: 50,
      maxOutputBytes: 1024,
      terminationGraceMs: 20,
    });

    await vi.advanceTimersByTimeAsync(100);
    const result = await resultPromise;

    expect(result.ok).toBe(false);
    expect(result.error).toContain("timed out");
    expect(child.kill).toHaveBeenNthCalledWith(1, "SIGTERM");
    expect(child.kill).toHaveBeenNthCalledWith(2, "SIGKILL");
  });

  it("fails visibly when combined output crosses its byte limit", async () => {
    vi.useFakeTimers();
    const child = new FakeBackendProcess();
    const resultPromise = collectBackendProcess(child as never, {
      timeoutMs: 1000,
      maxOutputBytes: 5,
      terminationGraceMs: 10,
    });

    child.stdout.emit("data", Buffer.from("123456"));
    await vi.advanceTimersByTimeAsync(30);
    const result = await resultPromise;

    expect(result.ok).toBe(false);
    expect(result.error).toContain("output limit");
    expect(child.kill).toHaveBeenCalledWith("SIGTERM");
  });

  it("keeps legitimate long operations beyond the normal timeout alive", async () => {
    vi.useFakeTimers();
    const normal = backendCommandPolicy(["status", "--json"]);
    const long = backendCommandPolicy(["update"]);
    expect(long.timeoutMs).toBeGreaterThan(normal.timeoutMs);
    expect(long.maxOutputBytes).toBeGreaterThan(normal.maxOutputBytes);

    const child = new FakeBackendProcess();
    let settled = false;
    const resultPromise = collectBackendProcess(child as never, long).then((result) => {
      settled = true;
      return result;
    });
    await vi.advanceTimersByTimeAsync(normal.timeoutMs + 1);
    expect(settled).toBe(false);

    child.stdout.emit("data", Buffer.from("complete"));
    child.emit("close", 0);
    await expect(resultPromise).resolves.toEqual({ ok: true, output: "complete" });
  });
});

describe("backend stream framing and cancellation", () => {
  const policy = backendCommandPolicy(["plugin", "context", "fetch"]);

  it("keeps interleaved stdout and stderr intact at every UTF-8 boundary", async () => {
    const child = new FakeBackendProcess();
    const result = collectBackendProcess(child as never, policy);
    const output = '{"path":"한글.md","formula":"∑ 𝛼 📈"}';
    const error = "한글 경고 ⚠️";
    const stdout = Buffer.from(output);
    const stderr = Buffer.from(error);
    for (let i = 0; i < stdout.length; i++) {
      child.stdout.emit("data", stdout.subarray(i, i + 1));
      if (i < stderr.length) child.stderr.emit("data", stderr.subarray(i, i + 1));
    }
    child.emit("close", 1);
    await expect(result).resolves.toEqual({ok: false, output, error});
  });

  it("counts bytes still waiting in a UTF-8 decoder against the shared cap", async () => {
    const child = new FakeBackendProcess();
    const result = collectBackendProcess(child as never, {...policy, maxOutputBytes: 3});
    child.stdout.emit("data", Buffer.from("가").subarray(0, 2));
    child.stderr.emit("data", Buffer.from("xy"));
    child.emit("close", 0);
    await expect(result).resolves.toMatchObject({ok: false, error: expect.stringContaining("output limit")});
  });

  it.each([true, false])("terminates on abort even with a late success, pre-stopped=%s", async early => {
    const child = new FakeBackendProcess();
    const controller = new AbortController();
    if (early) controller.abort();
    const result = collectBackendProcess(child as never, policy, controller.signal);
    controller.abort();
    child.stdout.emit("data", Buffer.from('{"ok":true}'));
    child.emit("close", 0);
    expect(child.kill).toHaveBeenCalledWith("SIGTERM");
    await expect(result).resolves.toMatchObject({ok: false, error: expect.stringMatching(/cancel/i)});
  });

  it("releases abort ownership once the command exits", async () => {
    const child = new FakeBackendProcess();
    const controller = new AbortController();
    const result = collectBackendProcess(child as never, policy, controller.signal);
    child.emit("close", 0);
    await result;
    controller.abort();
    expect(child.kill).not.toHaveBeenCalled();
  });

  it("targets the owned POSIX process group when translation is a child of the backend", async () => {
    const child = Object.assign(new FakeBackendProcess(), {pid: 2345});
    const controller = new AbortController();
    const kill = vi.spyOn(process, "kill").mockImplementation(() => true);
    try {
      const result = collectBackendProcess(child as never, policy, controller.signal, true);
      controller.abort();
      expect(kill).toHaveBeenCalledWith(-child.pid, "SIGTERM");
      expect(child.kill).not.toHaveBeenCalled();
      child.emit("close", 0);
      await expect(result).resolves.toMatchObject({ok: false});
    } finally {
      kill.mockRestore();
    }
  });
});
