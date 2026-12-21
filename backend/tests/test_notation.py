"""Literal math probes against real L1 rows, without model calls."""

from pathlib import Path

import pytest

from curator import db
from curator.retrieval.notation import formula_matches, has_notation


@pytest.fixture
def index(tmp_path: Path) -> Path:
    path = tmp_path / "math.sqlite"
    db.init_db(path)
    with db.connect(path) as conn:
        conn.executemany(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES (?, 'hash', 'md', 1, datetime('now'))",
            [("A.md",), ("B.md",)],
        )
    return path


def add(path: Path, text: str, source: int = 1, kind: str = "paragraph") -> str:
    span = db.upsert_source_span(
        path, source_id=source, relpath="A.md" if source == 1 else "B.md",
        content_hash=text, span_type=kind,
    )
    db.upsert_search_document(
        path, record_type="source_span", record_id=span, source_id=source,
        body=text, title="Projection", content_hash="hash", dependency_hash="dep",
        provenance={"source_span_ids": [span]},
    )
    return span


@pytest.mark.parametrize(("query", "latex", "wrong"), [
    ("$x^T F y=0$", "x^T F y = 0", "x^T F Y = 0"),
    ("$L^T M(Q)L=0$", "L^T M(Q)L = 0", "L^T M(Q)L > 0"),
    (r"$\Sigma'=JW\Sigma W^T J^T$", r"\Sigma' = J W \Sigma W^T J^T", r"\Sigma'=WJ\Sigma W^T J^T"),
    (r"$\frac{a-b}{a+b}$", r"\frac{a-b}{a+b}", r"\frac{a+b}{a-b}"),
    (r"$\frac{a}{b}$", r"\frac{a}{b}", r"\frac{b}{a}"),
    ("$x+y=0$", r"x\, + y = 0", "x/y=0"),
    ("$x+y=0$", r"x\quad + y = 0", r"x\quad - y = 0"),
    (r"$A_i=B_j$", r"A_{i} = B_{j}", r"A_{i} = B^{j}"),
    (r"$x_{i+1}=z$", r"x_{i+1}=z", r"x_i+1=z"),
])
def test_only_ordered_expression_with_original_offsets(
    index: Path, query: str, latex: str, wrong: str,
) -> None:
    head = "가정 𝑥 " * 450
    expression = "$$\n" + latex + "\n$$"
    add(index, "$" + wrong + "$")
    span = add(index, head + expression + "\n설명")
    assert formula_matches(index, "설명해줘 " + query) == [(span, len(head), len(head + expression))]


@pytest.mark.parametrize("question", [
    "ordinary notes", "$J$", "$100 and $200", r"\$x+y=0\$", "$$x+y=0",
    "-$x+y=0$", "~~~math\n$x+y=0$\n~~~", "\x60$x+y=0$\x60", "3.14", "",
    r"$\quad + = /$", r"$\{_\}$", r"$\!\,\;$",
])
def test_skip_weak_or_non_math_without_opening_db(tmp_path: Path, question: str) -> None:
    path = tmp_path / "unopened.sqlite"
    assert not has_notation(question)
    assert formula_matches(path, question) == []
    assert not path.exists()


def test_real_spans_only_and_scope_precedes_cap(index: Path) -> None:
    query = "$x+y=0$"
    for i in range(32):
        add(index, query + f" {i}")
    add(index, "\x60$x+y=0$\x60", 2)
    add(index, "~~~\n$x+y=0$\n~~~", 2)
    add(index, query, 2, "code")
    db.upsert_search_document(
        index, record_type="knowledge_unit", record_id="KNU-x", source_id=2,
        body=query, content_hash="hash", dependency_hash="dep",
    )
    db.upsert_search_document(
        index, record_type="source_span", record_id="SPAN-missing", source_id=2,
        body=query, content_hash="hash", dependency_hash="dep",
    )
    target = add(index, query + " only eligible paragraph", 2)
    assert formula_matches(index, query, source_ids=set()) == []
    assert formula_matches(index, query, source_ids={2}) == [(target, 0, len(query))]
    assert len(formula_matches(index, query)) == 8


def test_tail_precedes_other_expressions_and_repeated_spans(index: Path) -> None:
    first = add(index, "$a=b$")
    last = add(index, "$x=y$ twice $x=y$")
    hits = formula_matches(index, "$a=b$ " + "문장 " * 2500 + "$x=y$ 다시 $x=y$")
    assert hits == [(last, 0, 5), (first, 0, 5)]


def test_multiple_anchors_share_limit_and_preserve_both_targets(index: Path) -> None:
    for i in range(10):
        add(index, f"$x=y$ note {i}")
    other = add(index, "$a=b$")
    results = formula_matches(index, "$a=b$ and $x=y$")
    assert len(results) == 8
    assert results[0][0] != other
    assert results[1][0] == other


def test_unclosed_selection_does_not_consume_question(index: Path) -> None:
    span = add(index, "$x=y$")
    assert formula_matches(index, "clipped $x ...\n\nExplain $x=y$") == [(span, 0, 5)]


@pytest.mark.parametrize("question", [r"$\!+=\,$", r"$\{\}\quad+/\!$", r'$x="OR"$'])
def test_fts_operators_cannot_become_syntax(index: Path, question: str) -> None:
    add(index, "$x=y$")
    assert formula_matches(index, question) == []


@pytest.mark.parametrize("query", [r"\tag{29}", "Equation 29", "Eq. (29)", "식 (29)에서"])
def test_explicit_number_requires_a_delimited_tag(index: Path, query: str) -> None:
    add(index, r"See \tag{29} and $x=29$.")
    add(index, r"$$x+y=0\tag{290}$$")
    exact = r"$$x+y=0\tag{29}$$"
    span = add(index, exact, kind="equation")
    assert has_notation(query)
    assert formula_matches(index, query) == [(span, 0, len(exact))]
