# PR 212 review and qualification

Open, non-draft, unrevised when reviewed at db7c508e. The installed Claude
review command requires authenticated provider and gh calls, excluded to
respect the user's Keychain instruction. Used the documented independent
review fallback. Three reviewers covered CLAUDE.md, schema and code comments,
bug scan, blame and prior PRs (#211 and #209 had no contrary review threads).

- 98/100. A file called Model Selection.md or Crop Yield.pdf triggered the
  provider. Whole pin detection now uses type and the actual crop marker.
- 96/100 and 90/100 independently. A hidden, ready tab pinned via + was
  missing from inventory. Include it locally by key without enabling model
  access to other tabs. Both regressions failed before the change.
- 95/100. Counter fields are tracked. The UI does not display them separately.
  Fixed the English guide. Independent recheck reports no remaining findings.

Backend 2052 passed, 6 skipped, 4 expected failures. Ruff, mypy, testbed
status and spec sync passed. Plugin 1438 passed, 3 skipped. TypeScript and
production build passed. Synthetic before and after Gemini input estimates
using o200k_base for both versions: list 15888 to 0, writing judgment unchanged
at 15890, PDF 12135 to 6393, pinned fifth question 46543 to 8378, remote links
10372 to 4177, single reference 5811 to 2401. No estimate of MCP billing.
One captured native 10705 input event replayed as 21410 before and 10705 after.
