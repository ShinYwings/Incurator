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
