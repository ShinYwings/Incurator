# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- Plan 29c, local ranking review. A full-title question yields three
  authenticated PDF results but different-source diversification drops
  two of them altogether. Two of the kept hits can be bibliographies.
  Keep the confirmed paper's additional method passages as ordinary
  originals after existing priorities. Do not widen scope or silently
  delete a previously visible passage.
- Plan 29c review. A caption can extend into a second OCR window after
  “Fig. 3(b): ”, “Figure 2 — ” or “Table II – ”. Example body starts
  with "Fig. 3(b): " followed by "The visible panel shows a histogram. "
  18 times, "The measured range includes the displacement caused by
  sensor drift. " and "The lower panel was instead plotted with respect
  to central time. " 11 times. Reject the full caption, retaining prose
  "Figure 2a shows ..." as ordinary text.
- Plan 29c review. With query “range measurements sensor”, direct texts
  “The sensor obtains range measurements in our experimental setup.”
  and “The range measurements follow the convention of our training data.”
  nominate the unrelated sentence “We apply a color correction to the
  training data for our experimental setup.” Reject generic evidence.
- Plan 29c, repeat verification. Diversification recovery should not
  displace other verified evidence when a matching qualification is
  already present. One newly admitted lower-ranked tangent case was
  unrelated to the data-plane exception. Preserve explicit Korean
  lower bounds when English derivation changes a counted noun, e.g.
  “세 영상 이상” produces “three or more views” but the paper says
  “at least three images”. Do not treat views and images as aliases.
