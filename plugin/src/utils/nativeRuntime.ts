import type { SessionLockNative } from "./sessionLock";

declare const __INCURATOR_NATIVE_ID__: string;
const helper = require("../../nativeRuntime.cjs") as {
  loadNativeRuntime(directory: string, expectedId: string): SessionLockNative;
  installPluginArtifacts(source: string, destination: string): { id: string };
  verifyNativeRuntime(directory: string, expectedId?: string): { id: string };
};

export function loadNativeRuntime(pluginDirectory: string): SessionLockNative {
  if (typeof __INCURATOR_NATIVE_ID__ === "undefined") throw new Error("Native runtime build identity missing");
  return helper.loadNativeRuntime(pluginDirectory, __INCURATOR_NATIVE_ID__);
}
export const installPluginArtifacts = helper.installPluginArtifacts;
export function verifyActiveNativeRuntime(pluginDirectory: string): void {
  if (typeof __INCURATOR_NATIVE_ID__ === "undefined") throw new Error("Native runtime build identity missing");
  helper.verifyNativeRuntime(pluginDirectory, __INCURATOR_NATIVE_ID__);
}
