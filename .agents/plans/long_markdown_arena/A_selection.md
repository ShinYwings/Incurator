# Passage selection

The current selector in noteWindow.ts only looks for a question in multi-section
notes. Quick Query supplies both anchors, but loses its excerpt behind a giant
outline. The plugin guide promises the nearby selection and relevant passage.
Unbounded tag costs break the limit on repeated headings. Full-file automatic
summaries require a provider request and lose quotations. Local lexical
retrieval handles unsaved drafts, needs no index or provider tools and can fail
on paraphrases. Explicit heading resolution continues on the complete snapshot.

Decision and pseudocode

1. When the entire note fits, return the original bytes.
2. For reading, locate literal selection and specific question hits across the
   whole text. Include Korean short terms, unheaded files and long lines.
   Use marked windows, split between distant anchors when feasible, emit in
   document order. Charge separators and gaps. Never reinsert Select All.
3. Keep legacy edit SEARCH limits and exact lines. Bound the outline
   independently so a heading cannot displace all body evidence.
