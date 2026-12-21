# Budget Proposal: Share the available request space across Markdown sources
Date: 2026-12-21 | Agent Persona: Provider budget reviewer

## 1. Core Logic & Implementation

`handleSend` has no Markdown length gate. The CLI sends all text in
`LLMClient.messagesToCliPrompt`; Codex and AGY stream via stdin, Claude
uses argv. The catalog overrides the saved fallback, giving the configured
model 272,000 tokens. The sidebar grants every note that many UTF-16 units,
and independently affords the system prompt another full window. A visible
windowed tab does not deduplicate its separately truncated pin. The outline
limits only heading count. Clipping the wrapped body drops the closing tag.

A read-only in-memory esbuild probe of the sidebar and CLI flattening path
used a stub Obsidian host, automatic knowledge disabled, 272,000 model
capacity, a user question `방사휘도에 대한 결론은?`, and
`'양자 '.repeat(105000) + '\n## 방사휘도\nTAIL_ANSWER'`. No inference.

| Case | UTF-16 units | UTF-8 bytes |
|---|---:|---:|
| One visible tab | 274000 | 636658 |
| Two visible notes | 546201 | 1271497 |
| Visible plus newly refreshed pin | 546104 | 1271430 |
| One note preceded by a 320000-character heading | 544782 | 544810 |

All four lost the unique answer and closing background tag. Bytes measure
transport size. The provider's token count and exact rejection are unknown.

* Use one conservative allowance for the *current turn's Markdown* when
  assembling questions. Count UTF-8 bytes as an upper estimate on dense text,
  leave room for the system, conversational history, other evidence, selection
  markup, tools and response. Bound heading length independently before
  constructing the system. Keep a transport ceiling for Claude argv.
* Preserve a small note verbatim. Allocate short sources first, dividing spare
  space across longer included tabs and current Markdown attachments. For
  a large note compute a safe character window given the byte allowance,
  keeping omission markers and structure. A literal short selection takes
  priority. A large select-all is a long document, so never concatenate its
  entire body again. Keep user text, explicit line selections, prior messages,
  and existing edit SEARCH source behavior intact.
* Pass the question to the window selector. Keep a pin's live editor snapshot
  when captured and fall back to the configured vault reader for a hidden pin.
  Do this before truncation. Native/vault file attachments currently lose
  text after 50000 characters at attach time. Retain long Markdown only in
  the pending composer until Send, then include a question-aware bounded
  snapshot when storing a new attachment. Preserve historical attachment
  identity and never claim an excerpt is a full live body. Skip ranking
  during chip renders and initial automatic context bookkeeping.
* Validate the actual flattened CLI payload using the four cases above,
  plus a large pre-existing conversation, Korean focus, long unheaded text,
  a manually attached file, disabled tab, and selection plus question.
  Re-run existing pin identity, edit, PDF and Quick Query tests. Record a
  separate diagnostic if history by itself exceeds the model window.

## 2. Pros & Cons

Only document input changes. Working from captured editor strings needs no
vault writes, provider-specific tools or index, and deduplication remains
revision-safe. Reserving space is conservative for English. Historical text,
attachments, image or tool overhead may independently exceed the provider
window. Communicate that limit, preserve the conversation and avoid an
automatic retry after tool execution. Coarse budgeting cannot guarantee
exact token counts on every provider. A provider-specific tokenizer would
increase bundle size and still miss CLI-side prompt additions.
