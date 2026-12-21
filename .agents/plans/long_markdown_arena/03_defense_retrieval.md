# Critique on Retrieval Proposal, revised after budget and safety review
Date: 2026-12-21 | Agent Persona: Source and retrieval specialist

## 1. Vulnerabilities & Flaws

The transport probe confirms a warm pin can almost double the payload. Raw dropped files currently lose their tail before the prompt exists. Counting paths, keeping only the first term hit, and assuming selection length fits the allotted space all fail on realistic turns. Windowed Markdown edits must not offset the review range or silently broaden a selection.

## 2. Suggested Alternatives

Adopt the budget review corrections. Count actual emitted evidence rather than unique paths, including separate bounded windows from historical pins, and release no attachment body merely because a clipped tab with that path was sent. Retain a raw dropped Markdown attachment only locally before the first persistence. Compute that message's bounded snapshot using its own question. Preserve earlier stored range text and edit semantics. Apply projected retrieval to reading requests, preserving an exact short selection and explicitly marking partial coverage. Choose distant evidence by question specificity, looking beyond a common first term even in one long line. Return distinct short selection and question neighborhoods in source order when the latter would be outside the first. Reserve marker space and guard character boundaries. Keep the existing raw-source behavior on bulk edit calls. Limit each heading and the total outline so neither the popup nor the sidebar loses all body space. Verify a second question can see a different part of the same unsaved file, and that no hidden tab becomes an evidence source.
