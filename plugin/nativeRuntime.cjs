/* Shared build/install/runtime boundary. Never resolve the addon from cwd. */
const fs = require("node:fs");
const path = require("node:path");
const { createHash, randomBytes } = require("node:crypto");
const { createRequire } = require("node:module");
const targets = ["darwin-arm64", "darwin-x64", "linux-arm64", "linux-x64", "win32-arm64", "win32-x64"];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const inventoryId = files => sha(JSON.stringify(Object.entries(files).sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0)));

function checkedFile(root, relative) {
  if (!relative || relative.includes("\\") || path.posix.isAbsolute(relative) || relative.split("/").some(p => !p || p === "." || p === "..")) throw new Error("Unsafe native runtime path");
  let current = root;
  for (const part of relative.split("/")) {
    current = path.join(current, part);
    if (fs.lstatSync(current).isSymbolicLink()) throw new Error("Native runtime symlink refused");
  }
  if (!fs.lstatSync(current).isFile()) throw new Error("Native runtime file missing");
  return current;
}

function scan(root, prefix = "", files = {}) {
  for (const name of fs.readdirSync(path.join(root, prefix)).sort()) {
    const relative = prefix ? `${prefix}/${name}` : name;
    const entry = fs.lstatSync(path.join(root, relative));
    if (entry.isSymbolicLink()) throw new Error("Native runtime symlink refused");
    if (entry.isDirectory()) scan(root, relative, files);
    else if (entry.isFile()) files[relative] = sha(fs.readFileSync(path.join(root, relative)));
    else throw new Error("Unexpected native runtime entry");
  }
  return files;
}

function validateManifest(manifest) {
  if (manifest?.version !== 1 || manifest.packageVersion !== "1.4.0" || manifest.napi !== 8 ||
      !manifest.files || typeof manifest.files !== "object" || Array.isArray(manifest.files) ||
      !/^[a-f0-9]{64}$/.test(manifest.id) || inventoryId(manifest.files) !== manifest.id ||
      JSON.stringify(manifest.targets) !== JSON.stringify(targets)) throw new Error("Invalid native runtime manifest");
  for (const digest of Object.values(manifest.files)) if (!/^[a-f0-9]{64}$/.test(digest)) throw new Error("Invalid native runtime digest");
}

function verifyDirectory(root, manifest) {
  validateManifest(manifest);
  if (!fs.lstatSync(root).isDirectory() || fs.lstatSync(root).isSymbolicLink()) throw new Error("Invalid native runtime directory");
  for (const [relative, digest] of Object.entries(manifest.files)) {
    if (sha(fs.readFileSync(checkedFile(root, relative))) !== digest) throw new Error(`Native runtime digest mismatch: ${relative}`);
  }
  if (inventoryId(scan(root)) !== manifest.id) throw new Error("Unexpected native runtime files");
}

function verifyNativeRuntime(pluginDir, expectedId) {
  const manifest = JSON.parse(fs.readFileSync(checkedFile(pluginDir, "native-runtime.json"), "utf8"));
  validateManifest(manifest);
  if (expectedId && manifest.id !== expectedId) throw new Error("Native runtime changed on disk; reload Obsidian");
  const root = path.join(pluginDir, "native-runtime", manifest.id);
  if (fs.lstatSync(path.join(pluginDir, "native-runtime")).isSymbolicLink()) throw new Error("Native runtime symlink refused");
  verifyDirectory(root, manifest);
  return manifest;
}

function replaceFile(source, target) {
  const temporary = `${target}.${randomBytes(12).toString("hex")}.tmp`;
  try { fs.copyFileSync(source, temporary, fs.constants.COPYFILE_EXCL); fs.renameSync(temporary, target); }
  finally { if (fs.existsSync(temporary)) fs.unlinkSync(temporary); }
}

function installPluginArtifacts(source, destination) {
  const manifest = verifyNativeRuntime(source);
  const entries = ["styles.css", "manifest.json", "native-runtime.json", "main.js"];
  for (const entry of entries) checkedFile(source, entry);
  fs.mkdirSync(destination, { recursive: true });
  const parent = path.join(destination, "native-runtime");
  fs.mkdirSync(parent, { recursive: true });
  if (fs.lstatSync(parent).isSymbolicLink()) throw new Error("Native runtime symlink refused");
  const target = path.join(parent, manifest.id);
  if (fs.existsSync(target)) verifyDirectory(target, manifest);
  else {
    const staging = fs.mkdtempSync(path.join(parent, ".stage-"));
    try {
      for (const relative of Object.keys(manifest.files)) {
        const output = path.join(staging, relative);
        fs.mkdirSync(path.dirname(output), { recursive: true });
        fs.copyFileSync(checkedFile(path.join(source, "native-runtime", manifest.id), relative), output, fs.constants.COPYFILE_EXCL);
      }
      verifyDirectory(staging, manifest);
      fs.renameSync(staging, target);
    } finally { if (fs.existsSync(staging)) fs.rmSync(staging, { recursive: true }); }
  }
  // Activate only after immutable native bytes are complete. main.js goes last.
  for (const entry of entries) replaceFile(path.join(source, entry), path.join(destination, entry));
  return manifest;
}

// An export map may allow the package entry while hiding ./package.json.
// Resolve each dependency from its actual parent, then walk up from that
// entry to the matching manifest. Do not execute dependency code to find it.
function packageManifest(parent, name) {
  let dir = path.dirname(createRequire(parent).resolve(name));
  while (dir !== path.dirname(dir)) {
    const file = path.join(dir, "package.json");
    if (fs.existsSync(file) && JSON.parse(fs.readFileSync(file, "utf8")).name === name) return file;
    dir = path.dirname(dir);
  }
  throw new Error(`Missing native dependency manifest: ${name}`);
}

function buildNativeRuntime(pluginDir, packageJson = require.resolve("fs-native-extensions/package.json")) {
  fs.mkdirSync(pluginDir, { recursive: true });
  const staging = fs.mkdtempSync(path.join(pluginDir, ".native-build-"));
  const seen = new Map();
  function copyPackage(jsonPath) {
    const metadata = JSON.parse(fs.readFileSync(jsonPath, "utf8"));
    if (seen.has(metadata.name)) {
      if (seen.get(metadata.name) !== metadata.version) throw new Error("Conflicting native dependency versions");
      return;
    }
    seen.set(metadata.name, metadata.version);
    const root = path.dirname(jsonPath);
    const output = path.join(staging, "node_modules", metadata.name);
    fs.cpSync(root, output, { recursive: true, dereference: false, filter: candidate => path.relative(root, candidate).split(path.sep)[0] !== "node_modules" });
    for (const name of Object.keys(metadata.dependencies || {})) copyPackage(packageManifest(jsonPath, name));
  }
  try {
    if (JSON.parse(fs.readFileSync(packageJson, "utf8")).version !== "1.4.0") throw new Error("Native lock package must be exactly 1.4.0");
    copyPackage(packageJson);
    const files = scan(staging);
    for (const target of targets) {
      if (!Object.keys(files).some(file => file.startsWith(`node_modules/fs-native-extensions/prebuilds/${target}/`) && file.endsWith(".node"))) throw new Error(`Missing native prebuild: ${target}`);
    }
    const manifest = { version: 1, id: inventoryId(files), packageVersion: "1.4.0", napi: 8, targets, files };
    const parent = path.join(pluginDir, "native-runtime"); fs.mkdirSync(parent, { recursive: true });
    const destination = path.join(parent, manifest.id);
    if (fs.existsSync(destination)) verifyDirectory(destination, manifest);
    else fs.renameSync(staging, destination);
    const temporary = path.join(pluginDir, `.native-manifest-${randomBytes(8).toString("hex")}`);
    fs.writeFileSync(temporary, JSON.stringify(manifest, null, 2) + "\n", { flag: "wx" });
    fs.renameSync(temporary, path.join(pluginDir, "native-runtime.json"));
    return manifest;
  } finally { if (fs.existsSync(staging)) fs.rmSync(staging, { recursive: true }); }
}

function loadNativeRuntime(pluginDir, expectedId) {
  const manifest = verifyNativeRuntime(pluginDir, expectedId);
  if (!manifest.targets.includes(`${process.platform}-${process.arch}`) || Number(process.versions.napi || 0) < manifest.napi) throw new Error("Unsupported native session runtime");
  const packagePath = path.join(pluginDir, "native-runtime", manifest.id, "node_modules", "fs-native-extensions", "package.json");
  const native = createRequire(packagePath)(path.dirname(packagePath));
  if (typeof native.tryLock !== "function" || typeof native.unlock !== "function") throw new Error("Invalid native session binding");
  return native;
}

module.exports = { buildNativeRuntime, verifyNativeRuntime, installPluginArtifacts, loadNativeRuntime };
