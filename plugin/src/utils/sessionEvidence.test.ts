import { afterEach, describe, expect, it } from "vitest";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import type { ChatSession, SessionData } from "../types";
import { mergeSessionData, revisionKey } from "./sessionData";
import { readSessionAttachments } from "./sessionEvidence";

const roots: string[] = [];
afterEach(() => roots.splice(0).forEach(path => rmSync(path, { recursive: true, force: true })));
function chat(id = "s", turnId = "t"): ChatSession {
  return {id, title: "실험", updatedAt: 2, createdAt: 1,
    messages: [{id: "answer", role: "assistant", content: "이유", timestamp: 2, turnId}]};
}
function vault() {
  const root = mkdtempSync(join(tmpdir(), "session-evidence-")); roots.push(root);
  const folder = join(root, ".curator", "session-evidence", "s", "t");
  mkdirSync(folder, {recursive:true});
  writeFileSync(join(root,".curator","sessions.json"), JSON.stringify({chatSessions:[chat()]}));
  return {root, folder};
}
const row = {trace_id: "PTR-0123abcd", provenance_json: '{"version":1}', source_ids: "[3,2,3]"};
function receipt() {
  return {contractVersion:1, sessionId:"s", turnId:"t", assistantMessageId:"answer", launchId:"l",
    promptEvidence:{[row.trace_id]:row}};
}
describe("durable prompt receipts", () => {
  it("recovers an exact assistant turn even with another session active", async () => {
    const {root,folder} = vault();
    writeFileSync(join(folder,"op.json"), JSON.stringify(receipt()));
    const apply = await readSessionAttachments(root);
    const data: SessionData = {activeChatSessionId:"another", chatSessions:[chat("another"),chat()]};
    const result = apply(data);
    expect(result.chatSessions[0].promptEvidence).toBeUndefined();
    expect(result.chatSessions[1].promptEvidence?.[row.trace_id]).toEqual(row);
    expect(result.chatSessions[1].messages[0].promptTraceIds).toEqual([row.trace_id]);
    expect(result.chatSessions[1].messages[0].content).toBe("이유");
    expect(apply(result)).toEqual(result);
  });
  it.each([undefined, "zzzz"])("preserves the accepted witness %s across receipt-only edits", async revisionId => {
    const {root,folder} = vault();
    const session = {...chat(), revisionId};
    const before = revisionKey(session);
    writeFileSync(join(folder,"op.json"), JSON.stringify(receipt()));
    const apply = await readSessionAttachments(root);
    const state = apply({chatSessions:[session]});
    expect(state.chatSessions[0].updatedAt).toBe(2);
    expect(revisionKey(state.chatSessions[0])).toBe(before);
    const next = {...row, trace_id:"PTR-22222222"};
    writeFileSync(join(folder,"next.json"), JSON.stringify({...receipt(), launchId:"next",
      promptEvidence:{[next.trace_id]:next}}));
    const later = (await readSessionAttachments(root))(state).chatSessions[0];
    expect(revisionKey(later)).toBe(before);
    expect(later.messages[0].promptTraceIds).toEqual([row.trace_id, next.trace_id]);
  });
  it("refuses malformed terminal state in conflict snapshots", async () => {
    const {root} = vault();
    const path = join(root,".curator","sessions.sync-conflict-a.json");
    writeFileSync(path, JSON.stringify({chatSessions:[chat()], deletedSessionIds:"s"}));
    await expect(readSessionAttachments(root)).rejects.toThrow();
  });
  it("never transfers receipts from a superseded turn or a deleted chat", async () => {
    const {root,folder} = vault();
    writeFileSync(join(folder,"op.json"), JSON.stringify(receipt()));
    const winner = {...chat("s","other"), updatedAt:4};
    const conflict = join(root, ".curator", "sessions.sync-conflict-peer.json");
    writeFileSync(conflict, JSON.stringify({chatSessions:[winner]}));
    const apply = await readSessionAttachments(root);
    expect(apply({chatSessions:[chat()]}).chatSessions).toEqual([winner]);
    expect(apply({chatSessions:[],deletedSessionIds:["s"]}).chatSessions).toEqual([]);
    writeFileSync(conflict, "{");
    await expect(readSessionAttachments(root)).rejects.toThrow();
  });
  it("refuses to adopt a trace from the wrong attachment path", async () => {
    const {root,folder} = vault();
    writeFileSync(join(folder,"bad.json"), JSON.stringify({...receipt(), sessionId:"other"}));
    const apply = await readSessionAttachments(root);
    expect(() => apply({chatSessions:[chat()]})).toThrow();
    expect(apply({chatSessions:[chat()],deletedSessionIds:["s"]}).chatSessions).toEqual([]);
  });
  it("does not infer an empty canonical from a conflict or receipt alone", async () => {
    const {root,folder} = vault();
    rmSync(join(root,".curator","sessions.json"));
    writeFileSync(join(folder,"op.json"), JSON.stringify(receipt()));
    await expect(readSessionAttachments(root)).rejects.toThrow("canonical");
    rmSync(join(folder,"op.json"));
    writeFileSync(join(root,".curator","sessions.sync-conflict-a.json"), JSON.stringify({chatSessions:[chat()]}));
    await expect(readSessionAttachments(root)).rejects.toThrow("canonical");
  });
  it("uses the same revision ordering on replay and opposite merge directions", () => {
    const a = chat(), b = chat("s", "next");
    expect(revisionKey(a)).toBe("871a1a26dee13b424a549751fd85d1a52c364b709c160d900fbba4969a141981");
    const left = {chatSessions:[a]}, right = {chatSessions:[b]};
    expect(mergeSessionData(left,right)).toEqual(mergeSessionData(right,left));
    a.revisionId = "aa"; b.revisionId = "bb";
    expect(mergeSessionData(left,right).chatSessions[0].messages[0].turnId).toBe("next");
  });
});
