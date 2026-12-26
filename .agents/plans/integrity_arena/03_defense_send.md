# Sidebar revision
A raw value comparison alone is insufficient. Capture an input-event revision
and the current value before bundle verification. Clear only that revision
after the durable start, never overwrite a changed draft. Preserve unsaved
questions if the user is already drafting the next message, and do not
restore drafts or trace state onto a switched chat. Keep the user start
distinct from the transient assistant placeholder and make failures visible.
The abort test will let a late provider return valid JSON after the next
turn has begun. The first request's signal, not a dynamic request read,
controls eligibility to publish that result. Keep the last completed answer
intact. Bound process teardown separately from UI release.
