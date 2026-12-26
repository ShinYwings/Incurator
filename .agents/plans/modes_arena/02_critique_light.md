# Critique of control and project plans
2026-12-27 · Backend and scope review

## 1. Failure cases
The previously optional max-items flag may be omitted on stale clients.
Omitting a requested mode instead would send Search to a provider. A
changed launcher can leave a matching version string without launch
proof. A client does not necessarily share its check with the sidebar.
An unfinished popover fetch can resolve after an old mode was invalidated.
An explicit Refetch can replay a project turn using today's profile.

Ranking new workspace material on file timestamps alone rewards unrelated
experiments. A reference to an old dated result can be displaced. Taking
a selection is existing user intent, but silently adding every workspace
match to translation would grant additional provider access.

## 2. Alternatives
Require matching launch identity after a version check, fail visibly
for unverifiable profiles and never replay a provider request. Bind the
captured mode to lookup ownership, including pending/cached evidence and
Refetch. Test a negative cold-start check with an initial valid launch.
Keep named records above recent matches. Pass only the captured subject
to the backend, pairing scoped source passages with the selected workspace
excerpts at the answer boundary. A missing source should be disclosed
rather than replaced by a cross-project result or stale summary.
