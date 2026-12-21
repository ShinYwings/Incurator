
### PR #217 — see plans/14_contextual_retrieval.md, P4 review
- _REFERENCE parses 'Eq. (29a)' and '식 (29a)를 설명해줘' as '29'. With SPN-29 and SPN-29a indexed, formula_matches returned SPN-29 alone as exact, wrong source.
- _anchors returns early on ANY expression, dropping later explicit tags. Real selection layout 'See $p^T q=0$\n\n식 (29)의 기호를 설명해줘' with SPN-1 and SPN-29 returned only SPN-1. 'Explain Equation 29 and $x+y=0$' likewise dropped 29.
- With Private/** excluded, working='privateblocked' indexing Private/Off.md, literal='[[Open/On]]', persist=True returns only openallowed, False returns openallowed + privateblocked and fused includes blocked doc_id. ContextService filters displayed items later but persists fused diagnostics.
- Nine short Other headings in Open/Path.md each containing $$x+y=0$$ A{i}, one longer Target with same formula. '[[Open/Path#Target]] $x+y=0$' working=unrelated returns zero and 'No complete indexed passage'; link alone returns Target.
- Body `intro `×1400+`$J=A+B$ exact result`: 1200-char indexed passage, selected at 1600 tokens. Same SPAN also returned by entity → substituted 8420-char text, omitted, zero evidence.
- Symbol extraction treats every character in `$$L=\text{camera}$$` as a symbol, eagerly attaching `$a$ denotes an unrelated coefficient.`. Backtick-wrapped `$J$ means an example.` also gets promoted for `$$J=AB$$`.
- Two 'Projection' hits with different $…\tag{29}$ expressions and exact locator.relpath values A.md/B.md yielded byte-identical model input after swapping those paths.
- Workspace Demo with Private/** excluded, translated query 'privateblocked' only matches hidden source, base query 'openallowed' matches visible. One invocation writes two scoped_hybrid_search QTRs (0 and 1 evidence), both workspace_id='default' although compiled policy.workspace_id='demo'.
- Source registered '기하/비공개.md', span relpath=NFD(same), source_exclude=(NFD('기하/**'),). policy.allows_source(NFD(path)) False under prior filtering. New search.query(policy=policy,persist=True) returns blocked body for both literal [[기하/비공개]] and ordinary 'classified' search.
