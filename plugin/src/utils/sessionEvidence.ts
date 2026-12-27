import { createHash } from "node:crypto";
import { promises as fs, realpathSync } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import type { ChatSession, PromptEvidence, SessionData } from "../types";
import { reconcileSessionData, revisionKey } from "./sessionData";
import { validatedSessionData } from "./sessionStore";
import { withSessionLock, type SessionLockNative } from "./sessionLock";

interface Receipt {
  contractVersion: 1;
  sessionId: string;
  assistantMessageId: string;
  turnId: string;
  launchId: string;
  promptEvidence: PromptEvidence;
}

const validId = (value: unknown): value is string =>
  typeof value === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(value);

// Read immutable sidecars before entering the synchronous adapter.process
// callback. Never follow linked directories into unrelated vaults.
async function entries(directory: string) {
  try {
    if (!(await fs.lstat(directory)).isDirectory()) throw new Error("Invalid session directory");
    return await fs.readdir(directory, {withFileTypes:true});
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ENOENT") return [];
    throw err;
  }
}

async function readReceipts(directory: string) {
  const receipts: {sessionId: string; turnId: string; raw: string}[] = [];
  for (const session of await entries(directory)) {
    if (!validId(session.name)) continue;
    const folder = join(directory, session.name);
    for (const turn of await entries(folder)) {
      if (!validId(turn.name)) continue;
      const path = join(folder, turn.name);
      for (const file of await entries(path)) {
        if (!file.name.endsWith(".json") || file.name.startsWith(".")) continue;
        if (!file.isFile()) throw new Error("Invalid receipt file");
        receipts.push({sessionId:session.name, turnId:turn.name,
          raw:await fs.readFile(join(path, file.name), "utf8")});
      }
    }
  }
  return receipts;
}

// Sidecars never create sessions. A losing revision cannot contribute an
// attachment unless its exact assistant and turn are still in the winner.
function attach(session: ChatSession, turnId: string, raw: string): void {
  // Deleted and superseded turns have no authority. An unrecognized file
  // under one of those turns must not block the user's remaining chats.
  if (!session.messages.some(m => m.role === "assistant" && m.turnId === turnId)) return;
  const receipt: Receipt = JSON.parse(raw);
  if (receipt.contractVersion !== 1 || Object.keys(receipt).length !== 6 ||
      receipt.sessionId !== session.id || receipt.turnId !== turnId ||
      !validId(receipt.assistantMessageId) || !validId(receipt.launchId) ||
      !receipt.promptEvidence || typeof receipt.promptEvidence !== "object" ||
      !Object.keys(receipt.promptEvidence).length ||
      Object.entries(receipt.promptEvidence).some(([key, row]) =>
        !/^PTR-[A-Za-z0-9_-]+$/.test(key) || row?.trace_id !== key)) {
    throw new Error("Invalid session diagnostic receipt");
  }
  const message = session.messages.find(m => m.role === "assistant" &&
    m.id === receipt.assistantMessageId && m.turnId === receipt.turnId);
  if (!message) return;
  // An attachment must not change the accepted witness. A random tie
  // breaker could put this very same session below the DB revision. Pin a
  // legacy digest before updating its projected promptTraceIds.
  const prior = revisionKey(session);
  const evidence = session.promptEvidence ??= {};
  for (const [id, row] of Object.entries(receipt.promptEvidence)) {
    const current = evidence[id];
    if (current?.finished_at && row.finished_at && current.output_hash !== row.output_hash) {
      throw new Error("Conflicting completed diagnostic receipts");
    }
    // Keep the backend row opaque. Only the backend owns the portable codec.
    if (!current || (!current.finished_at && row.finished_at)) {
      evidence[id] = row;
    }
    const ids = message.promptTraceIds ??= [];
    if (!ids.includes(id)) {
      ids.push(id);
    }
  }
  session.revisionId = prior;
}

export type ReconcileSessionAttachments = (state: SessionData) => SessionData;

export async function readSessionAttachments(vaultRoot: string): Promise<ReconcileSessionAttachments> {
  const root = join(vaultRoot, ".curator");
  const conflicts: SessionData[] = [];
  let canonical = false;
  for (const file of await entries(root)) {
    if (file.name === "sessions.json") {
      if (!file.isFile()) throw new Error("Linked chat store");
      canonical = true;
    }
    if (!/^sessions\.sync-conflict-.*\.json$/.test(file.name)) continue;
    if (!file.isFile()) throw new Error("Invalid session conflict");
    const raw = JSON.parse(await fs.readFile(join(root, file.name), "utf8"));
    conflicts.push(validatedSessionData(raw));
  }
  const receipts = await readReceipts(join(root, "session-evidence"));
  if (!canonical && (receipts.length || conflicts.length)) {
    throw new Error("Missing canonical chat store with outstanding session evidence");
  }
  return data => {
    data = reconcileSessionData(data, {chatSessions:[]});
    for (const peer of conflicts) data = reconcileSessionData(data, peer);
    const live = new Map(data.chatSessions.map(s => [s.id, s]));
    for (const receipt of receipts) {
      const session = live.get(receipt.sessionId);
      if (session) attach(session, receipt.turnId, receipt.raw);
    }
    return data;
  };
}

export function sessionLockDirectory(): string {
  return join(homedir(), ".incurator", "session-locks");
}

export async function desktopSessionCommit<T>(
  vaultRoot: string,
  loadNative: () => SessionLockNative,
  action: (apply: ReconcileSessionAttachments) => Promise<T>,
): Promise<T> {
  if (!vaultRoot) throw new Error("Cannot lock sessions without a local vault.");
  const key = createHash("sha256").update(realpathSync.native(vaultRoot)).digest("hex");
  const directory = sessionLockDirectory();
  await fs.mkdir(directory, { recursive:true, mode:0o700 });
  if (!(await fs.lstat(directory)).isDirectory()) throw new Error("Linked session lock directory");
  return withSessionLock(join(directory, key + ".lock"),
    async () => action(await readSessionAttachments(vaultRoot)), {loadNative});
}
