const { installPluginArtifacts } = require("./nativeRuntime.cjs");
const path = require("node:path");
if (process.argv.length !== 4) throw new Error("Usage: node install-native.cjs SOURCE DEST");
installPluginArtifacts(path.resolve(process.argv[2]), path.resolve(process.argv[3]));
