# Prompt proposal: compact instructions at the point of use
Date: 2026-12-16 | Agent Persona: Frontend specialist

## 1. Core Logic & Implementation

Keep a small common reading, citation, math, and no-direct-edits policy.
Name the answer language only in the existing latest-request bridge. Emit
the exact diff example and phase markers on edit-likely turns and keep
enough inline format information for unexpected edit requests. Remove the
sidebar's recent-message replay and non-active Markdown duplicate where
the original history and included tab text already reach the user message.
Keep labels, paths, outlines and active markers. Resolve links only from
included content. Do not drop independent pinned refs, cropped images,
bibliographies, previous replies or explicit user actions.

Quick Query should keep a short system policy and one final read-only
boundary. Use a compact provider-aware pointer rule for the actual document.
No image-reader promise on CLI. Skip vault fetch, cache and pending evidence
when Knowledge is off, retaining the selection, pinned sources, question,
requested documents and reference resolution. Test actual rendered overhead,
conditional block mentions and preserved capabilities with synthetic inputs.

## 2. Pros & Cons

This targets repeated instructions and content without setting shorter
user-text ceilings or changing persisted records. A stricter conditional
prompt risks losing valid edits or weakening late-session focus. Retain
the final invariant anchor, an always-on write guard and parser-compatible
fallback syntax. No backend ingestion contract changes.
