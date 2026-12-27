# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- Plan 29a, private probe. Search seeds can match a paper title or an
  unrelated method instead of the mechanism in the retrieved passage.
  The projection source alone can hide a mixed-source entity. Recheck
  complete canonical support and preserve scope, explicit pages and
  previous expansion handles.

- PR #232 review, paper claims. Query "3 calibrated cameras fewer
  observations fallback" promotes "The local solver requires a minimum
  of three calibrated beacons for stable triangulation." Both use
  (3, calibrated). "We compare baseline runs.\nFigure 1. We develop a
  sparse calibrated beacon solver for stable triangulation." also
  promotes a caption, as does Table 1. Correct both before release.
- PR #232 review, workspace. "Sensor drift 42mm 결과 대조해줘" (also
  42개, 13ns, 42도를) loses the numeric answer despite preserving "42 mm".
  Preserve the existing literal result for attached units and counters,
  without breaking 2DGS, View42 or Scan8D method identifiers.
- PR #232 review, exact search_hit and source_span originals both count
  toward the single-PDF check. Mixed input from two files was accepted.
- PR #232 review, graph. The publication sentence "The Polar Flux
  Tracking paper was published in 2022." passes a title-only match.
  "Explain the drift displacement method in Polar Flux Tracking pp.
  5–6 only." allows a new candidate citing page 24. A JSON surrogate
  ["\ud800"] or 1100-level nested array in support can crash the read.
  Reject each unsupported candidate without suppressing healthy results.
- A clipped primary preview can itself hide the claim. Preserve visible
  evidence when recovering the missing sentence. A project-only "fusion
  step" must remain visible when the paper does not name the operation.
- Also decline ties between separated passage windows. The same phrase
  followed by ACCEPTED and REJECTED cannot select the first occurrence.
  A graph description repeating its own title must not outrank the
  method that explains it. Add both to Plan 29b regression coverage.
- Query "3 beacons" must not accept 1,003 beacons, 1/3 beacons or
  twenty three beacons. An earlier explanation that includes the short
  condition in the same ID can preserve both via compact_condition.
- Plan 29b further examples. "Sensor drift: check 10fps result" loses
  "Measured 10fps FAIL" without the adjacent query phrase, likewise for
  42dB, 12GB, 4프레임. "깊이 보정을" must protect "깊이 보정은 FAIL".
- Plan 29b. "A study of Polar Flux Tracking" and publication metadata
  are still promoted when the title occurs in body prose. Keep real
  explanations containing "presented in [19]" and require extra terms.
- Follow-up 29b. A line break or double space before beacons can
  collapse the counted unit to "calibrated". The same caption guard
  must recognize "Table IV." as well as "Table 1.".
