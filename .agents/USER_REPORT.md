# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #231 review → plans/28a_review.md. Native denials assume .obsidian* configuration. Obsidian's Vault.configDir explicitly allows another name. A vault using e.g. .desktop has no rule for these actual plugin archives/settings while :root remains readable. Pass the actual config directory and deny it literally, retaining .obsidian* compatibility. Cover a nonstandard directory with a profile test.
- PR #231 review → plans/28a_review.md. Example A Send is in flight, user deletes unrelated C (5475–5496 queues a save), peer tombstones A so the actual first commit selects B. The rejection path clones uncommitted A including the failed question into the visible transcript. Second commit installs B and deleteChatSessionById only refreshes controls. This leaves A shown under B or a replaced same-ID transcript, risking stale history on retry. Rebind to the verified winner when live selection has not intentionally switched, retaining unrelated pending edits. Test a real overlapping queue + remote tombstone/replacement, not just a mock that returns proof.
- PR #231 review → plans/28a_review.md. With no pending successor, committed is assigned directly to mutable plugin.sessionData and returned as the batch proof. Every coalesced caller receives the same reference. const p = plugin.saveSessionData(), q = plugin.saveSessionData(); await p; plugin.sessionData.chatSessions[0].messages = []; (await q).chatSessions[0].messages is now empty even when the committed bytes contain the question. Return a separate small immutable receipt for the committed active session.
- PR #231 review → plans/28a_review.md. Never search hidden directories for evidence also forbids an explicitly requested L3/L4 lookup in .curator/Collections or .curator/index.md. Narrow the prompt to private paths or allow those public projections by name. A user-renamable reference label is not guaranteed to be a paper title.
