import { config } from "dotenv";
import { existsSync } from "fs";
import nativeRuntime from "./nativeRuntime.cjs";
import path from "path";
import esbuild from "esbuild";

if (existsSync(".env.local")) {
  config({ path: ".env.local" });
}
config();

const isProduction = process.argv.includes("--production");
const isWatch = process.argv.includes("--watch");
const pluginDir = process.env.OBSIDIAN_PLUGIN_DIR;
// Bundle locally first. The installer must verify the complete native
// closure before the destination can observe a new main.js, even in watch mode.
const runtime = nativeRuntime.buildNativeRuntime(process.cwd());
const deploy = {
  name: "install-plugin-artifacts",
  setup(build) {
    build.onEnd(result => {
      if (!result.errors.length && pluginDir && path.resolve(pluginDir) !== process.cwd()) {
        nativeRuntime.installPluginArtifacts(process.cwd(), path.resolve(pluginDir));
      }
    });
  },
};

const context = await esbuild.context({
  entryPoints: ["main.ts"],
  bundle: true,
  external: [
    "obsidian",
    "electron",
    "fs-native-extensions/package.json",
    "@codemirror/autocomplete",
    "@codemirror/collab",
    "@codemirror/commands",
    "@codemirror/language",
    "@codemirror/lint",
    "@codemirror/search",
    "@codemirror/state",
    "@codemirror/view",
    "@lezer/common",
    "@lezer/highlight",
    "@lezer/lr",
  ],
  format: "cjs",
  target: "es2020",
  logLevel: "info",
  sourcemap: isProduction ? false : "inline",
  treeShaking: true,
  outfile: "main.js",
  define: { __INCURATOR_NATIVE_ID__: JSON.stringify(runtime.id) },
  plugins: [deploy],
  platform: "node",
  minify: isProduction,
});

if (isWatch) {
  await context.watch();
  console.log("Watching for changes...");
} else {
  await context.rebuild();
  await context.dispose();
}
