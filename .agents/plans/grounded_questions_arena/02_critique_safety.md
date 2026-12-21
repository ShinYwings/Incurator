# Critique on the retrieval proposal
Date: 2026-12-21 | Agent persona: Adversarial reviewer

## 1. Vulnerabilities & Flaws

The same document appearing in both tab lists is a weak test. Both A and
B may remain open for several questions. A prior automatic chip records
the file identity but may omit active status and body in saved chat.
If the user changed focus, both notes can match the two sets. Current
pin and previous auto chip membership are equally insufficient as proof.
An older explicit selection in A followed by a new one in A is also a
topic switch, even when the typed words match.

The new hint affects evidence gathering. Selection text can contain
commands, citations or a link. Sending the hint to locator, action or
policy code changes intent. Persisting the last result across unrelated
popup questions, including a slow pending fetch, reuses stale evidence
under the wrong heading. A backend retrieval query may reach another
provider, making it important to respect current inclusion and scope.

## 2. Suggested Alternatives

Resolve a single source for each turn independently. Prefer the current
explicit subject and reject conflicting, excluded or ambiguous sources.
If a previous explicit selection has changed, score the current one.
For an ambiguous previous tab set, abstain from borrowing a subject.
Use an earlier successful user's literal question only for the same
document's reading excerpt. Keep a fresh, bounded selection separate
from all command routing and page/link resolution. Reject a stale
workspace result both before reuse and on late completion. Add fixtures
for two same-name notes, identical tab sets with switched focus, a changed
selection and Knowledge disabled while an earlier popup request is pending.
