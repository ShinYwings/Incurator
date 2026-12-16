# Providers Proposal: Verify launched capabilities
Date: 2026-12-16 | Agent Persona: CLI and HTTP transport specialist

## 1. Core Logic & Implementation

Use the shared static catalogue. Match [Codex models](https://learn.chatgpt.com/docs/models)
and the December 16 desktop model metadata. Prefer GPT-6.2 Sol low, permit
GPT-6.3 Astra when available, preserve explicitly selected legacy models.
Codex 0.155.1 on PATH bundles only earlier models and fails Sol. Desktop
0.177.1 works with Sol. Use an actual compatible binary and retain stdin,
JSON events, last-message capture and native containment. A per-call model
override must use that model's available effort levels.

[Claude Code](https://code.claude.com/docs/en/model-config) documents Opus
5.5, Sonnet 5.5, Haiku 5.5 and Fable 5.2 at medium effort by default. The 5.5
models require 2.1.280, 2.1.284 and 2.1.293 respectively. Keep earlier choices.
Preserve local Ollama discovery and add verified Gemma 4 and Qwen 3.5 options.

Use [DeepSeek Flash](https://api-docs.deepseek.com/quick_start/pricing/) for
vision, keep Pro text only. Send low, high or max on both HTTP paths and
replay separate reasoning content only inside the original tool loop per
[thinking mode](https://api-docs.deepseek.com/guides/thinking_mode). Test
request payloads with synthetic image, assistant and tool messages.

## 2. Pros & Cons

Offline menus are deterministic but cannot prove account eligibility. Both
local Codex binaries accept arbitrary effort names, yet neither bundles
GPT-6.3 Astra. Persistent is a separate multi-stage mode. Omit it until
verified for the single-turn CLI path. Preserve saved settings, separate
credentials and all prior tool boundaries.
