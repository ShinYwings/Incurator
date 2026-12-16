# Critique on Provider and context proposal
Date: 2026-12-16 | Agent Persona: Prompt boundary reviewer

## 1. Vulnerabilities & Flaws

The current edit detector requires both a verb and a Markdown target.
"이 문장을 고쳐줘" misses the target, while "link" alone and substrings
such as "all" may trigger edits. The last assistant message may be a
blank streaming placeholder. Silently omitting diff syntax based on this
heuristic alone risks breaking previously accepted requests. Sidebar link
resolution reads activeCtx.fileContent even for eye-excluded tabs. Quick
Query checks its cache before provider invocation, so suppressing only a
new fetch still injects prior evidence. Pinned PDF selections can coexist
with an active Markdown tab and must not lose pointer support.

## 2. Suggested Alternatives

Keep compact inline fallback syntax even for unknown requests and the full
edit example only for explicit edits. Preserve all four phase markers on
likely edits. Consider nonblank previous answers and included refs when
deciding the mode. Guard automatic evidence at entry, before pending/cache
use, then test an On→Off follow-up. Do not conflate explicit wikilinks in the
latest question with links from an excluded file. Exercise a Markdown-only
popover on CLI and a pinned PDF within a Markdown sidebar separately.
