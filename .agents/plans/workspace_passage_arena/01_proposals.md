# Independent proposals
Retrieval review isolated two separate failures. Both the BM25 snippet
and note window can spend available matches on resolved path words. In the
synthetic counterexample a longer ID with a common filename term beats the
exact token. Removing the name from one stage alone was insufficient. Remove
only resolved ranges at both stages on named notes. Retain original ranking.

The interface reviewer proposed making the requested alphanumeric token win
over a file mention. Also considered explicit pending-task detection with
a unique unchecked row, fenced and checked-row negatives and no substitution
of a different ID. Only the explicit question can nominate a path.

The performance reviewer identified repeated tokenization of every line
before slicing. Defer it to returned hits. Keep low-scoring named positives
even below the cutoff. A synthetic broad search created 143 previews rather
than four. Preserve the order of ties and document quality multipliers.
