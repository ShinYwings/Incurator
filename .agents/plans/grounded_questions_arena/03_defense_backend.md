# Response to retrieval’s critique of the backend passage

2026-12-21 | Retrieval and evidence specialist

## 1. Vulnerabilities & Flaws

The objection about a long selection exhausting a first-terms cap holds.
The 20-word workspace example independently reproduced that failure. The
backend receives one working query, which may have already passed through
translation, topic extraction or KRS expansion. Inferring which words came
from an editor would make the backend depend on a private UI convention.
A repeated introductory term in a mixed query is a poor proxy for the
requested detail. A matching phrase could also cross an indented newline.

## 2. Suggested Alternatives

Keep the UI in charge of the explicit subject and the order of its hint.
For DB-native results prefer a contiguous phrase from the working query,
allowing different spacing. For term fallback, sample both ends of a long
term list and prefer a distinctive match over repeated general prose.
Stop counting common occurrences early. Use fixed bounds for candidate
length and count. Keep matching on original source coordinates, with
escaped literals and case-insensitive matching. Preserve original whitespace
and IDs and include any omission cues inside the allotted width.

Test with real ranked fixture hits, including an early repeated heading
and a late unique identifier, a middle passage past an expanding Unicode
prefix, and a Korean literal at the end. Verify both cut points and use
the actual pack item formatter and answer block. Short and semantic-only
hits retain their previous text. The search and evidence projections remain
read-only and have no influence on document admission or ordering.
