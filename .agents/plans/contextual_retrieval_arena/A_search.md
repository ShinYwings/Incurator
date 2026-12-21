# A. Literal references in a semantic query
[Cursor's research](https://cursor.com/blog/semsearch) pairs semantic
retrieval with literal search. [Its indexing description](https://cursor.com/blog/secure-codebase-indexing)
uses syntax-aware chunks. Our unit is an indexed source span with a path,
section, page and evidence id. We already have lexical, vector, graph and
reranked retrieval. The missing step is retaining structured references
through English derivation. A change in embedding granularity would require
reindexing and still not prove a sign or subscript match.

    preserve original alongside working query
    resolve unique registered paths and optional headings within the lens
    probe the current L1 index for explicit math with bounded FTS
    check each candidate in its own delimiters and retain matching offsets
    combine the direct source passages and ordinary native hits once
    persist one trace of the delivered candidates

Do not infer equality of algebraically related formulae or freshness of the
disk file from an indexed expression. Leave the D2 ranker unchanged.
