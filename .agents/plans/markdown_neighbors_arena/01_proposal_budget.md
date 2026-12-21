# Budget Proposal: Recover a short adjacent reading anchor
Date: 2026-12-21 | Agent Persona: Performance reviewer

## 1. Core Logic & Implementation

The sidebar already pairs an included editor by path with the newest explicit
reference and calls the selector with its captured content and original line.
Keep the reference unchanged. Work only in the reading selector on this one
string. Preserve all matches whose first character is on the declared line,
including a literal that also appears elsewhere.

When the line no longer matches, try the previous or next physical line.
Require a nonblank original selection, exact character equality, and a unique
occurrence in this buffer. Search again from one character after the first
match so overlapping duplicates are detected. Preserve original offsets and
the existing allowance. Never search by filename or inspect other tabs.
Limit this extra path to the smaller of the passage allowance and 2048
UTF-16 units. The normal question fallback and explicit primary block remain
available if placement fails.

## 2. Pros & Cons

This fixes line 53 drifting to 54 without guessing on duplicated text. It
reuses the existing projection, requires no vault read and adds no text to
the request. It declines large or distant stale anchors. A long literal
scan can block Obsidian's main thread even if the literal fits the full
Markdown allowance. On this host, one Node 22 indexOf over 500000 A
characters and 100000 B characters took about 0.6 ms for a 2048-character
half-A half-B literal and 374 ms for a 96000-character one. These are local
stress samples, not a benchmark guarantee.
