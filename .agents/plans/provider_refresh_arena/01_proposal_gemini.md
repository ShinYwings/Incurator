# Gemini Proposal: Verify actual Antigravity launches
Date: 2026-12-16 | Agent Persona: CLI compatibility specialist

## 1. Core Logic & Implementation

Incurator uses `agy`. Its locally installed 1.2.11 CLI lists Hydrogen and
Neon with low, medium, high and xhigh, plus Carbon, Claude Opus 5.5 and
Claude Sonnet 5.5 with low, medium and high. Use Hydrogen medium in place of
Flash as the first catalogue entry and fallback constant. It supports all
consumer tiers. Neon is the paid-plan default with a 512K window.
See [Google models](https://antigravity.google/docs/models/) and
[headless flags](https://antigravity.google/docs/cli/headless/).

Use the existing separate `--model` and `--effort` flags. Select only an
effort supported for the actual family in both clients. For a fixed variant
or unknown custom ID, avoid reusing the prior family's setting. Preserve
directly configured backend pins and replace only recognized obsolete plugin
choices on load or refresh. Keep the full request in the print argument,
retain OS and CLI containment, and keep the current JSON stream parser.

Private synthetic HELLO checks used an empty temporary working directory,
the existing backend OS sandbox with extra production vault read denial,
scrubbed IDE variables, CLI sandbox and no tools. Neon xhigh and Hydrogen
medium both succeeded with separate flags, despite local help omitting xhigh.
The fixed Hydrogen medium slug also worked. Gemini 3.8 Flash failed with
unsupported effort at medium, and unrecognized model without effort. An
extra stdin marker did not reach the answer. An empty print argument with
stdin failed with an empty prompt error.

## 2. Pros & Cons

A static inventory avoids a live lookup on every turn and preserves offline
menus. Actual entitlement differs by account. Google still documents
Enterprise-only Gemini 3.x and Argon, so explicit custom slugs must survive
even when they are absent from the local menu. Fixed IDs such as
`gemini-3.8-flash-medium` allow those users to pin a variant.
