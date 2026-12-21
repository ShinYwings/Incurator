# Retrieval Proposal: Use an exact same-file match after a stale line
Date: 2026-12-21 | Agent Persona: Source and retrieval specialist

## 1. Core Logic & Implementation

The sidebar already binds the latest enabled explicit line reference to the matching visible editor by full path when no live highlight remains. The stored reference is a separate primary block. Its text and original line range must remain unchanged. The bug is confined to the placement of the live background. The helper in noteWindow.ts correctly declines a literal starting after the named line, but a deictic question then gets opening text even when that literal occurs once in the document.

Preserve the existing match on the original line first. On a read-only miss, with a line hint and a nonblank selection, look for the entire literal in the captured text of that file. Use its position only if the first occurrence exists and a second search from one code unit later fails. This counts overlapping matches. Reuse the existing neighborhood renderer and omission accounting. Do not search another file, infer an edit location, open an excluded tab, create a new primary block or change stored data.

## 2. Pros & Cons

Uniqueness in the named buffer is independent of mentions in other notes. A shift of any distance can be recovered after inserted lines without new state. However, a literal can remain unique after the intended passage is deleted and a different passage still mentions it. A global match therefore does not prove the origin of text. Long repetitive substrings may also cost more to verify than a typical heading. Test these risks before broadening the original strict location policy.
