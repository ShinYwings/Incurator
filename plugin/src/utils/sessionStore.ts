import type { SessionData } from "../types";
import {
  atomicWriteVaultText,
  readJsonObjectState,
  type VaultTextAdapter,
} from "./durableJsonStore";
import { mergeSessionData, normalizeSessionData } from "./sessionData";

export class SessionStoreBlockedError extends Error {
  constructor(kind: "corrupt" | "unreadable") {
    super(`canonical session store is ${kind}`);
    this.name = "SessionStoreBlockedError";
  }
}

export type SessionStoreState =
  | { kind: "missing" }
  | { kind: "valid"; value: SessionData }
  | { kind: "corrupt"; raw: string; error: unknown }
  | { kind: "unreadable"; error: unknown };

const adapterQueues = new WeakMap<object, Map<string, Promise<void>>>();

// Validate the parsed object once. Normalization also sanitizes sync fields.
function validatedSessionData(parsed: unknown): SessionData {
  if (
    typeof parsed !== "object" ||
    parsed === null ||
    Array.isArray(parsed) ||
    !Array.isArray((parsed as { chatSessions?: unknown }).chatSessions)
  ) {
    throw new TypeError("session store must contain a chatSessions array");
  }
  return normalizeSessionData(parsed as Partial<SessionData>);
}

function queueFor(adapter: VaultTextAdapter): Map<string, Promise<void>> {
  let queue = adapterQueues.get(adapter);
  if (!queue) {
    queue = new Map<string, Promise<void>>();
    adapterQueues.set(adapter, queue);
  }
  return queue;
}

export async function readSessionStore(
  adapter: VaultTextAdapter,
  path: string
): Promise<SessionStoreState> {
  const state = await readJsonObjectState(adapter, path);
  if (state.kind !== "valid") return state;
  try {
    return {
      kind: "valid",
      value: validatedSessionData(state.value),
    };
  } catch (error) {
    return { kind: "corrupt", raw: state.raw, error };
  }
}

// Creation needs a typed preflight. For a proven existing file only use this
// extra read to classify a failure before the atomic callback was entered.
async function checkCanonicalStore(adapter: VaultTextAdapter, path: string) {
  const state = await readSessionStore(adapter, path);
  if (state.kind === "corrupt" || state.kind === "unreadable") {
    throw new SessionStoreBlockedError(state.kind);
  }
  return state.kind;
}

export function writeMergedSessionStore(
  adapter: VaultTextAdapter,
  path: string,
  local: SessionData | string,
  knownExisting = false
): Promise<SessionData> {
  const queues = queueFor(adapter);
  const previous = queues.get(path) ?? Promise.resolve();
  // The coalescer already owns immutable JSON. Direct callers with a mutable
  // object get the same isolation before they join the per-path queue.
  const localSnapshot = validatedSessionData(JSON.parse(
    typeof local === "string" ? local : JSON.stringify(local)
  ));
  let result: SessionData;
  const operation = previous
    .catch(() => undefined)
    .then(async () => {
      if (!knownExisting && await checkCanonicalStore(adapter, path) === "missing") {
        result = localSnapshot;
        await atomicWriteVaultText(adapter, path, JSON.stringify(result, null, 2));
        return;
      }

      // Always merge inside process, even when a previous load succeeded.
      // A peer can edit the file or add deletion tombstones between saves.
      let entered = false;
      let merged: SessionData | undefined;
      let candidate: string | undefined;
      const committedRaw = await adapter.process(path, (currentRaw) => {
        entered = true;
        let current: SessionData;
        try {
          current = validatedSessionData(JSON.parse(currentRaw));
        } catch {
          throw new SessionStoreBlockedError("corrupt");
        }
        merged = mergeSessionData(localSnapshot, current);
        candidate = JSON.stringify(merged, null, 2);
        return candidate;
      }).catch(async (error: unknown) => {
        // Never reconstruct a disappeared known store from stale local data.
        if (!entered) await checkCanonicalStore(adapter, path);
        throw error;
      });
      // Byte equality proves the adapter committed our sanitized candidate.
      // If the adapter returned other text, only that text can drive the UI.
      if (merged && committedRaw === candidate) {
        result = merged;
        return;
      }
      try {
        result = validatedSessionData(JSON.parse(committedRaw));
      } catch {
        throw new SessionStoreBlockedError("corrupt");
      }
    });

  queues.set(path, operation);
  return operation.finally(() => {
    if (queues.get(path) === operation) queues.delete(path);
  }).then(() => result!);
}
