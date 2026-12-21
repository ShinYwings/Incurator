
- PR #215. Plan 12_grounded_questions.md. A second session could reuse A's
  selection and workspace through an interactive trace or a late response.
  Attach results only to the same terminal turn. Prevent invalidated sends.
- PR #215. Selection in A, switch to B before mousedown on A's floating
  trigger. The popup can bind A's text to B. Bind before focus can move.
- PR #215. Workspace query "Plucker", matching line "Plücker KNOWN_ANSWER "
  followed by 120 repetitions of "words ". The clipped BM25 snippet's added
  "..." is absent from the source. Never discard this normalized match.
- PR #215, plan 12_grounded_questions.md. “모델 구조를 변경하면서 성능이 왜 떨어졌어?” and “학습률을 변경하면서 어떤 현상이 나타났어?” both flip false→true, re-enabling whole-draft edit context for plain reading questions.
- PR #215, plan 12_grounded_questions.md. Query 'Plucker Schon', source '## Plücker\n' + 'draft '.repeat(1200) + '\nPlücker Schön KNOWN_ANSWER...'. 1a6656bc and d3b1a965 retain KNOWN_ANSWER, 99bb5d6c loses it. Same failure for a truly clipped line ending in 'words '.repeat(120) versus 1a6656bc.
- PR #215, plan 12_grounded_questions.md. A→B switch persists that flag via :4913/:4955 even though no answer was added, so back on A the Continue control (:3269) is gone.
