# Request sizing and source identity

The CLI and API both consume the sidebar message list. Source limits in
isolation miss competing tabs, saved pins and other payloads. Session sync
discards auto bodies and preserves explicit references. A final text slice
would remove the current question and corrupt edit anchors. A history window
was reverted in v0.82.3. Preserve the entire conversation.

Decision and pseudocode

1. Capture enabled editor revisions on Send. Defer file excerpt selection
   until the question exists. Cap new file snapshots before persistence.
2. Assemble the usual messages. Keep read-only Markdown sources separate from
   their labels and boundaries until the system, dialogue and other text are
   known. Preserve PDF and edit paths. Reuse only exact same-source evidence.
3. Subtract fixed text from a conservative model allowance, leave provider
   headroom, share the remaining budget across documents, redistributing
   unused room. Project temporary copies including historical files and
   oversized reading selections. Never change persisted line targets.
4. Verify actual flattened messages. Count bytes separately from tokens.
   If the dialogue alone is excessive, keep it and explain the limitation.
