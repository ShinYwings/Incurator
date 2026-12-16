# Defense on Gemini and context proposals
Date: 2026-12-16 | Agent Persona: CLI compatibility specialist

## 1. Vulnerabilities & Flaws

Prompt transport by print argument can break at the OS argument limit even
after compressing redundant text. Plain stdin was ignored in print mode.
The suggested stream input format with a plain string in `message` also
failed on both tested families with a Go object decode error.

## 2. Suggested Alternatives

For the plugin use the [documented stream format](https://antigravity.google/docs/cli/headless/#stream-prompts-from-stdin).
With `--input-format stream-json --output-format stream-json`, omit `-p` and
write exactly one newline-terminated `{"event":"user","message":{"content":"…"}}`
then EOF. Existing OS sandbox, CLI sandbox, timeout, log file and slash-command
suppression worked together. The installed CLI returned the exact multiline
prompt's requested marker on Hydrogen medium and Claude Sonnet 5.5 medium
with separate model and effort flags, without tool steps. A separate Hydrogen
probe with 600,000 bytes of JSON whitespace before the object also succeeded
without sending an oversized model prompt. Test both spawning and completion
input writes, early exit and cancellation. Backend structured output still
requires its existing single JSON envelope and full print argument.

## 3. Verification of inherited project context

The built sidebar launcher returned both synthetic Korean open-tab names, and
the completion launcher returned the selected Korean popup marker. Neither
used tools. These probes used private temporary roots and omitted production
settings synchronization. A separate temporary Git repo had unique markers in
its root AGENTS.md and GEMINI.md. Launching from the plugin's normal
`.cache/cli` layout on agy 1.2.11 returned the marker even on a local-only
popup with no tools. Suppressing slash commands did not prevent this. Adding
literal Seatbelt read exclusions for just the two files made the marker
disappear on the same request. This aligns with [Google rule discovery](https://antigravity.google/docs/rules/).
In the actual checkout these files occupy 51,897 and 24,777 bytes respectively.
The separate CLAUDE.md is 51,889 bytes. These are input file sizes, not a
measurement of billable tokens.

Confine the exclusions to the plugin cache's repository, leaving user rules,
vault paths and global settings intact. Use the [Claude-specific setting](https://code.claude.com/docs/en/memory#exclude-specific-claudemd-files)
where possible. Avoid `--bare` and `--safe-mode` because they disable auth or
MCP capabilities. Verify missing files and symlinks, and keep Linux bind
mounts restricted to existing regular developer files.

Claude 2.1.268 qualified against a private loopback API with synthetic
settings, generated markers and dummy credentials. Without exclusions it sent
both the repo and user-level instruction markers. A per-launch
`--settings` value containing absolute `claudeMdExcludes` removed only the
repo marker. Paths with glob characters required literal character classes.
