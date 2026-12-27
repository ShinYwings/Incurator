# Plan 30c — isolate invalid alias metadata and bound example roles

## 1. Problem
PR #234 second review. See 30c_guard_arena/00_problem.md.

## 2. Scope
Only the local alias path in the compiler. Do not change ordinary parser
contracts or the interpretation of reference files on other paths.

## 3. Decision
Preserve raw YAML indentation, verify against the parsed text and fail
the one group on invalid metadata. A code occurrence may not supply a
prose or equation role even if the historical type was different.

## 4. Tests
Reproduce an impossible date next to a healthy alias, invalid YAML,
nested type fields, multiline metadata and a nested fenced equation.
Verify full Linux rebuild parity and run all gates.

## 5. Risk
A rejected group can retain previews. Require new evidence to mark a
passage verified. Never edit source documents or historical types.

## 6. Inner fence review
An exact full interior block may only veto an unverified preview's
equation role. Check the content hash inside the fence, never infer
based on a truncated substring. No body or location is granted.

Use the opening delimiter and length to recognize a closing line. Test
closed, unfinished and longer examples, keeping every interior line.

## 7. Review results
The repository review command still failed OAuth. Two independent reviewers
reproduced the YAML indentation issue. Both verified its closure. The
unfinished fence finding was rechecked with six fresh synthetic traces.
All 44 focused hydration tests pass. Linux rehearsal retained matching
document IDs, titles, bodies and chunk inputs. Historical fragments are
not treated as confirmed passages.
