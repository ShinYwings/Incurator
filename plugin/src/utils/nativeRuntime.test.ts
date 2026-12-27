import { createRequire } from "node:module";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { afterEach, expect, it } from "vitest";

const require = createRequire(import.meta.url);
const runtime = require("../../nativeRuntime.cjs");
const paths: string[] = [];
afterEach(() => paths.splice(0).forEach(p => rmSync(p, { recursive: true, force: true })));
function fixture() {
  const root = mkdtempSync(join(tmpdir(), "native-runtime-test-")); paths.push(root);
  const source = join(root, "source"), dest = join(root, "dest");
  mkdirSync(source); mkdirSync(dest);
  for (const file of ["main.js", "manifest.json", "styles.css"]) writeFileSync(join(source, file), file);
  runtime.buildNativeRuntime(source, require.resolve("fs-native-extensions/package.json"));
  return { source, dest };
}
it("installs a self-contained runtime and loads from an unrelated directory", () => {
  const { source, dest } = fixture();
  const manifest = runtime.installPluginArtifacts(source, dest);
  const binding = runtime.loadNativeRuntime(dest, manifest.id);
  expect(typeof binding.tryLock).toBe("function");
  expect(readFileSync(join(dest, "main.js"), "utf8")).toBe("main.js");
  expect(() => runtime.loadNativeRuntime(dest, "0".repeat(64))).toThrow();
});
it("rejects tampering before replacing installed entry files", () => {
  const { source, dest } = fixture();
  const manifest = runtime.installPluginArtifacts(source, dest);
  writeFileSync(join(dest, "main.js"), "previous");
  const file = Object.keys(manifest.files)[0];
  writeFileSync(join(source, "native-runtime", manifest.id, file), "tampered");
  expect(() => runtime.installPluginArtifacts(source, dest)).toThrow();
  expect(readFileSync(join(dest, "main.js"), "utf8")).toBe("previous");
});
it("preserves existing runtime bytes and refuses a corrupt installed directory", () => {
  const { source, dest } = fixture();
  const manifest = runtime.installPluginArtifacts(source, dest);
  const file = Object.keys(manifest.files)[0];
  const target = join(dest, "native-runtime", manifest.id, file);
  writeFileSync(target, "corrupt");
  expect(() => runtime.installPluginArtifacts(source, dest)).toThrow();
  expect(readFileSync(target, "utf8")).toBe("corrupt");
});
it("packages transitive dependencies even when ./package.json is private", () => {
  const { source } = fixture();
  const manifest = runtime.verifyNativeRuntime(source);
  for (const name of ["require-addon", "bare-addon-resolve", "bare-module-resolve", "bare-semver", "which-runtime"]) {
    expect(manifest.files[`node_modules/${name}/package.json`]).toMatch(/^[a-f0-9]{64}$/);
  }
  expect(runtime.buildNativeRuntime(source).id).toBe(manifest.id);
});
