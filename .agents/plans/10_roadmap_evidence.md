# v0.82.10 evidence

Rollback 912d6fe1, schema 14. Existing complex_math_backprop testbed with
ResNet fixture returned status ok. Separate reference model tests cover remote
Zotero access without copying sources. No production reindex or configuration
write. Synthetic two-tab sidebar measured 8608 characters (prior answer and
secondary body each twice), Markdown popup 5923, PDF popup 7287. See Arena for
live AGY and Codex probes. Post-change gates pending.

## Measured results on 2026-12-16

Same fixtures, Knowledge disabled, synthetic note contents only. The assembled
text now contains 2,578 sidebar characters (both bodies and each prior answer
once), 1,267 Markdown Quick Query characters and 1,568 PDF Quick Query
characters. The reductions of 70%, 79% and 78% apply to these short examples.
They exclude CLI overhead and are not token or cost guarantees. A separate
select-all test on 600,000 characters retained a single marked 500,000-character
window and bounded selection hints even with a partial highlight crossing
its boundary. Saved chat and editor contents are unchanged.

[Antigravity](https://antigravity.google/docs/models/) and
[headless mode](https://antigravity.google/docs/cli/headless/) checked with
agy 1.2.11. The prior 3.8 Flash preset was rejected. Gemini 4 Neon at xhigh
and Hydrogen responded. [Codex models](https://learn.chatgpt.com/docs/models)
checked against desktop CLI metadata. Standalone 0.155.1 rejected GPT-6.2 Sol
and the bundled 0.177.1 succeeded. Both Hydrogen and Sol correctly returned
two synthetic Korean names from open documents and a selection-specific
popup marker via the plugin launcher. These isolated probes skip production
MCP synchronization. No personal document was used. Claude CLI exclusions
were checked on loopback. No live Claude, DeepSeek or Ollama generation.
Linux sandbox command assembly is tested, not a live Linux provider login.

## Review and gates

PR #211 opened for the required pre-CI review. The actual Claude plugin command
`/code-review:code-review 211` failed with expired OAuth and could not refresh.
Following the existing user waiver in RELAY, three independent reviewers
checked CLAUDE.md compliance, introduced bugs, git history, previous PRs and
source comments. This is a fallback review, not a successful Claude run.
All findings at or above 80 were reproduced and fixed. The DeepSeek payload
now resolves both saved aliases and prior effort, legacy GPT-5.6 Sol/Terra
retain valid effort, edit targets preserve the original Markdown lines,
and bulk edit requests and neutral questions have separate regression cases.
Recheck found oversized selection duplication. Exact-window, select-all and
cross-boundary coverage passed after bounding the cue.

Final local checks passed. Backend 2,051 passed, 6 skipped, 4 expected failures.
Ruff clean, mypy 134 sources. Plugin 1,364 passed, 3 skipped. TypeScript and
production esbuild passed. Testbed status returned ok. CLI model and config
help checks passed. Production last_root unchanged. No database changes.
