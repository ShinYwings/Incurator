# Critique on budget proposal after safety review
Date: 2026-12-21 | Agent Persona: Provider budget reviewer

## 1. Vulnerabilities & Flaws

The review correctly identifies a second overflow route in a saved
whole-file pin. The same CLI probe now drives `handleSend`, which proves
that the first two saves occur before materialization. A newly refreshed
pin saved 272042 characters. An existing 315020-character pin plus an ordinary
question produced 316788 characters without any open tab. A Ctrl+A line
selection is also explicit editable data. Clipping the stored selection but
retaining the original range would be unsafe for edit review. Existing reading
selection tests expect primary focus. Existing edit tests require exact source
and scope. This issue cannot be addressed with a blind final string slice.

## 2. Suggested Alternatives

Count every distinct historical Markdown body toward the request allocation,
projecting oversized reading references from the originals into temporary
excerpts with visible omission markers. Preserve every message and the
source of each saved reference. Allow full-body ownership only after complete
delivery. Either keep the pin excerpt separately or label repeated excerpts
as such. Keep ordinary explicit selections verbatim. For an oversized
reading-only Markdown selection mark the original range as partial on the
provider copy. Never feed that copy into edit application. Keep exact inputs
for edit ranges and intact user questions. Snapshot newly attached Markdown
before the first save. Selection and file bodies can both reinsert the
entire note, so verify both primary and background closing tags.

The ignored probe `.cache/long-markdown/probe.cjs` uses stub UI and inference
with real Send, session sanitization and CLI prompt serialization. Run it
against a synthetic expansion of the ResNet testbed note, Korean notes,
two tabs, disabled tab, visible and replayed file pins, heading, select-all,
picker, drop, unheaded and long dialogue cases. Compare UTF-16 and UTF-8
measurements separately from any provider-reported token counts.
