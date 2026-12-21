# Defense and revision on popup and sidebar source safety
Date: 2026-12-21 | Agent persona: Adversarial reviewer

## 1. Vulnerabilities & Flaws

Retrieval correctly challenges a source inferred after refresh. Earlier
Quick Query turns record questions and answers without identity. A delayed
response may arrive after dismissal or a second popup. Backend review also
found that refetch uses the current workspace. A captured selection could
be interpreted as a locator in an unrelated document if it were prepended
to every copy of the question.

## 2. Suggested Alternatives

Scope each popup instance to its own originating source. Compare full
Markdown paths or the PDF document identity. Keep the current selection
and question unmodified. Bind the cache and any later completion to that
instance and topic. Test identically named notes under different paths
with different answers under the same heading, simultaneous popups and
reopening after dismissal. Native PDF refresh must still see revised
content on the same path.

In sidebar, the provenance test must check both the assembled prompt and
the actual fetch calls. A pointer inside an explicitly supplied current
crop remains eligible even when its tab is inactive. Use its own identity.
A historical crop, plain text and a new unrelated PDF are independent.
Only use the literal question plus an eligible current PDF selection for
locator resolution. Reject conflicting identities and keep known local
evidence if no safe reader exists. Check a provider launch delayed until
after focus has changed, including a subsequent continuation round.
Refetch should reuse a request's original workspace and query and install
the pack only while that trace remains current.
