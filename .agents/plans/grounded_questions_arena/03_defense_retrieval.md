# Defense and revision of the retrieval proposal
Date 2026-12-21 | Agent persona — Markdown and workspace retrieval

## 1. Vulnerabilities & Flaws

Safety is correct about ambiguous tabs. Both A and B may be included on
successive turns while focus moves from A to B. Current file membership in
the previous set would prove nothing about the previous subject. Even a
single matching path is insufficient if a fresh explicit selection has
changed the subject. Quick Query caches and in-flight requests can outlive
the state that authorized them.

Workspace tokenization normalizes to NFKD before matching. Applying a Hangul
suffix matcher after that normalization would miss composed syllables. A
standalone Korean noun can also end in a character that looks like a particle.
Replacing the original token outright makes that noun disappear.

## 2. Suggested Alternatives

Require a unique subject for each turn independently. The caller supplies
the immediately previous user question and its known source, or omits the
previous turn. Accept only an exact nonempty source match on a short,
unambiguous reference. A new explicit focus wins. Keep this local to current
Markdown reading. Do not query on earlier selections, assistant words,
historical attachments or ambiguous active tabs. Preserve prior messages
in their original turn. Verify switching peers rejects stale completions.

Apply workspace query expansion to composed Korean text and keep the exact
query available. Reuse existing index pages and reselect bounded excerpts
only after ranking. Verify the consulted path and actual body that reach
the formatter. Preserve the literal prompt and all policy decisions when
adding authorized selection text to a retrieval query. Knowledge off must
skip automatic retrieval even if a previous popup already had evidence.
