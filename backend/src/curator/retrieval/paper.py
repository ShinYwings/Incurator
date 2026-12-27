"""Verify a named paper's indexed method paragraphs before replacing a global search."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..db._entities import _loads_obj
from ..path_refs import _validate_relative
from ..pipeline.source_spans import classify_span_loss
from ..source_identity import normalize_relpath
from .materializer import pdf_page_revision
from .models import EvidenceItem, QueryRequest
from .natural import _DOCUMENT, _FIELDS, _SOURCES, _usable
from .notation import _register_code_guard

_CONSTRAINED = re.compile(
    r'(?:^|\s)-\S|["`]|\[\[|\b(?:papers|studies|versus|vs|except|excluding|figures?|tables?|pages?)\b'
    r'|\b(?:fig|tab|pp?)\.\s*\d|\d+\s*(?:쪽|페이지)|(?:그림|도표|표)\s*\d|논문들|다른\s*논문'
    r'|\b(?:contradict\w*|conflict\w*|survey|overview|without|ignore|exclude)\b'
    r'|(?:쪽수|페이지(?:\s*번호)?)\s*(?:은|는)?\s*[:：#=]?\s*\d'
    r'|모순|상충|(?:논문|[a-z0-9+#])(?:은|는|을|를|만)?\s*(?:제외|빼고|말고|대신)', re.I,
)
_NON_PROSE = re.compile(
    r'^(?:\||[-*]?\s*\[\d+\]|(?:fig(?:ure)?|table)\.?\s*(?:\d+|[IVX]+)\b)',
    re.I,
)
_HEADING = re.compile(r"^(?:\*\*|_)([^*_.:]{3,70})[.:](?:\*\*|_)\s+")


def secondary_passage(text: str) -> bool:
    # An explicit figure label can repeat many terms without explaining
    # the mechanism. A prose reference to a figure remains eligible.
    if re.match(r"\s*(?:\*\*-+ Start of picture text|Fig(?:ure)?\.?\s+\d+[.:])", text, re.I):
        return True
    # An inferred reference heading can label the paper's actual conclusion.
    # Require an isolated author list, publication year and venue or pages.
    line = text.strip()
    return bool(
        "\n" not in line
        and re.match(r"^-\s+(?:\[\d+\]\s+)?[A-Z][\w .'-]{1,60},\s+[A-Z][\w .'-]{1,60},", line)
        and re.search(r"\b(?:19|20)\d{2}\b", line)
        and re.search(r"_[A-Z][^_]+_|\bpp\.\s*\d+|\barXiv:\d{4}\.\d{4,5}\b", line)
    )


def _stem(w: str) -> str:
    # Fold regular plurals and adverbs in titles, terms and body alike.
    return (w[:-2] if len(w) >= 7 and w.endswith("ally") else
            w[:-3] + "y" if w.endswith("ies") and len(w) > 4 else
            w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)


def _words(text: str) -> set[str]:
    return {_stem(w) for w in re.findall("[a-z]{3,}", text.lower())}


_GENERIC = _words(
    "paper study method research result experiment compare explain work model previous other using "
    "can proposed new algorithm used better worse than those these earlier prior existing current "
    "this that the which how when where with from for are and does have has their they more less"
)


def _title_phrase(path: str) -> str:
    # Some reference imports join a surname and "et al." directly to the
    # final title word. Only strip that complete attribution pattern.
    name = re.split(r"(?:19|20)\d\d\b| - ", Path(path).stem, maxsplit=1)[0]
    name = re.sub(r"(?<=[a-z])[A-Z][a-z]+ et al\.$", "", name)
    return " " + " ".join(re.findall("[a-z0-9]+[+#]*|[가-힣]+", name.lower())) + " "


def _paper(conn: sqlite3.Connection, question: str, policy: CurationPolicy | None) -> tuple[int, str] | None:
    # Only the user's original words can scope the lookup. PDF projections
    # may be named .md and have a separate Markdown note with the same title.
    raw = re.findall("[a-zA-Z0-9]+[+#]*|[가-힣]+", question)
    query = " " + " ".join(raw).lower() + " "
    rows = conn.execute("SELECT id,relpath FROM sources WHERE file_type='pdf' LIMIT 4097").fetchall()
    if len(rows) > 4096:
        return None
    found = []
    fragments: set[str] = set()
    independent = False
    for sid, path in rows:
        # Imported reference names may append a publication year directly
        # to the final word. Do not count the author or parent folder.
        name = re.split(r"(?:19|20)\d\d\b| - ", Path(path).stem, maxsplit=1)[0]
        title = re.findall("[a-zA-Z0-9]+[+#]*|[가-힣]+", name)
        if not title:
            continue
        # A three-word sequence, distinctive two-word ending or exact
        # mixed-case method name can resolve a title. Never break ties by ID.
        words = [w.lower() for w in title]
        hits = {f" {a} {b} {c} " for a, b, c in zip(words, words[1:], words[2:]) if f" {a} {b} {c} " in query}
        ending = (len(title) >= 2 and (len(title) == 2 or f" {words[-3]} " not in query)
                  and min(map(len, title[-2:])) >= 4 and f" {words[-2]} {words[-1]} " in query)
        alias = len(title[0]) >= 5 and re.search("[a-z][A-Z]", title[0]) and title[0] in raw
        if hits or ending or alias:
            fragments.update(hits)
            independent |= bool(ending or alias)
            # A matching prefix cannot disambiguate a conflicting edition.
            # Refuse completion of the title by extending one of its tokens.
            for a, b in zip(words, words[1:]):
                if re.search(rf" {re.escape(a)} {re.escape(b)}[a-z0-9+#]", query):
                    return None
            # A pair of names elsewhere may be local experiment names.
            # Only the resolved title can introduce the other subject here.
            if re.search(rf" {re.escape(words[-1])} (?:v\d+ |(?:과|와) [a-z])", query):
                return None
            found.append((sid, normalize_relpath(path)))
    if len(found) > 1 and not independent:
        # A trigram wholly inside the one requested title can name another
        # paper incidentally. Refuse copies, extensions and any independent
        # fragment elsewhere, even when a policy would hide the competitor.
        names = [_title_phrase(path) for _, path in found]
        full = [i for i, phrase in enumerate(names) if phrase in query]
        if len(full) == 1:
            i = full[0]
            phrase = names[i]
            if (len(phrase.split()) >= 4 and sum(phrase in other for other in names) == 1
                    and all(query.count(part) == phrase.count(part) for part in fragments)
                    and not re.search(re.escape(phrase) + r"(?:v\d+ |(?:과|와) [a-z])", query)):
                found = [found[i]]
    if len(found) != 1:
        return None
    sid, path = found[0]
    try:
        _validate_relative(path)
    except ValueError:
        return None
    return (sid, path) if policy is None or policy.allows_source(path) else None


def _verified_page(row: sqlite3.Row, policy: CurationPolicy | None) -> int | None:
    # A verified physical page can supersede an old section page. Suppress
    # the latter's heading when the resolver has only page-level proof.
    proof = _loads_obj(row["provenance_json"])
    page = proof.get("page_number") if isinstance(proof, dict) else None
    if type(page) is not int or page <= 0 or not _usable(row, policy, {}):
        return None
    revision = pdf_page_revision(
        {**row, "section_title": row["original_heading"]}, row["source_hash"], page,
        file_only=proof.get("file_only") is True,
    )
    return page if revision == proof.get("pdf_page_revision") else None


def _method_terms(request: QueryRequest) -> str:
    # A Korean request for source locations can introduce a trailing
    # "page numbers" in the translation. Only ignore that presentation
    # hint. Never remove an actual locator or alter the search query.
    terms = request.working_query
    if re.search(r"쪽수|페이지\s*번호", request.question):
        label = re.search(r"(?<!\S)page numbers?\.?\s*$", terms, re.I)
        if label and not re.search(r"\d\s*$", terms[:label.start()]):
            return terms[:label.start()].rstrip()
    return terms


# A caption can span several overlapping windows. Detect it before
# slicing, leaving sentence subjects such as "Figure 2a shows" intact.
_CAPTION = re.compile(
    r"(?:^|(?<=[.!?]))\s*(?:fig(?:ure)?|table)\.?\s+(?:\d+|[IVX]+)(?:[a-z]|\([a-z0-9]+\))?\s*[.:–—-]",
    re.I | re.M,
)


def _page_window(body: str, topics: set[str]) -> str:
    # OCR can flatten captions, bibliography and prose into a single
    # page. Resume after a caption only at an independent section.
    # Never splice text or let a distant topic complete a weak window.
    if (_CITATION_LABEL.search(body.lower()) or classify_span_loss(body)
            or "Start of picture text" in body or "```" in body or "watermark" in body.lower()):
        return ""
    best = ""
    score = (0, False, False)
    tied = False
    blocks = _CAPTION.split(body)
    for index, block in enumerate(blocks):
        if index:
            heading = re.search(r"(?m)^\d+(?:\.\d+)+\s+[A-Z]", block)
            if not heading:
                continue
            block = block[heading.start():]
        # Overlap by half a window so a passage straddling a cut can
        # still be returned intact. Include the end of the page.
        for start in range(0, max(1, len(block) - 600), 600):
            window = block[start:start + 1200]
            # A cut through a word must not create a matching term.
            if start and block[start - 1].isalnum():
                window = re.sub(r"^\w+", "", window)
            if len(block) > start + 1200 and block[start + 1200].isalnum():
                window = re.sub(r"\w+$", "", window)
            window = window.strip()
            hits = topics & _words(window)
            if (len(window) < 60 or len(hits) < 2 or secondary_passage(window)
                    or any(_NON_PROSE.match(line.strip()) for line in window.splitlines())):
                continue
            rank = (len(hits), bool(_METHOD.search(window)), bool(_CONDITION.match(window.lower())))
            if rank > score:
                best, score, tied = window, rank, False
            elif rank == score and window != best:
                tied = True
    return "" if tied else best


def named_passages(
    path: Path, request: QueryRequest, policy: CurationPolicy | None,
) -> list[EvidenceItem]:
    """Supply a method ranking only when multiple topic words survive in current L1 text."""
    from .lexical import parse_query

    # A second method can be absent from the index. Do not mistake its
    # absence for a uniquely scoped request.
    if (request.source_key or request.is_knowledge_question is False
            or re.search(r"\b(?:compar|contrast)\w*\b.*\b(?:with|to|against|and)\b", request.question, re.I | re.S)
            or _CONSTRAINED.search(request.question) or _CONSTRAINED.search(_method_terms(request))):
        return []
    with db.connect(path) as conn:
        conn.execute("BEGIN")
        paper = _paper(conn, request.question, policy)
        if paper is None:
            return []
        sid, name = paper
        terms = " ".join(parse_query(f"{request.question} {_method_terms(request)}").terms)
        # A request for exceptions applies to every method in the paper.
        # Counting it as a topic rewards unrelated caveats over the rule.
        topics = _words(terms) - _words(Path(name).stem) - _GENERIC - {"exception"}
        if len(topics) < 2:
            return []
        # Keep code suppression and revision checks identical to other
        # source-span reads. Never infer relevance from a partial scan.
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        rows = conn.execute(
            f"""SELECT {_FIELDS}, s.source_id, s.toc_id, s.page_number, s.section_title AS original_heading,
                       src.content_hash AS source_hash, d.provenance_json
                {_SOURCES} {_DOCUMENT}
                WHERE s.source_id=? AND s.span_type='paragraph' AND d.doc_id='DOC-source_span-'||s.id
                  AND length(d.body) BETWEEN 60 AND 8192
                ORDER BY length(d.body)>1200 LIMIT 1025""", (sid,),
        ).fetchall()
    if len(rows) > 1024:
        # A partial scan of long pages cannot invalidate a complete
        # short-paragraph ranking or produce a new OCR nomination.
        rows = [row for row in rows if len(row["body"]) <= 1200]
        if len(rows) > 1024:
            return []
    native = _words(request.question)
    acronyms = _words(" ".join(re.findall(r"(?<![A-Za-z])[A-Z]{3,}(?![A-Za-z])", request.question))) & topics
    phrases = _link_terms(request.working_query)[1] if acronyms else set()
    supported: set[str] = set()
    ranked = []
    for row in rows:
        if len(row["body"]) > 1200:
            continue
        text = row["body"].strip()
        if _NON_PROSE.match(text) or secondary_passage(text) or classify_span_loss(text):
            continue
        heading = _HEADING.match(text)
        body = text[heading.end():] if heading else text
        hits = topics & _words(body)
        if not hits or not (page := _verified_page(row, policy)):
            continue
        # Count a heading when a topic recurs in the explanation or the
        # user names the method with two words and prose backs another term.
        head = topics & _words(heading[1]) if heading else set()
        direct = head if len(head & native) >= 2 else head & hits
        rank = (len(direct), len(hits), bool(heading), -page, len(text), row["id"])
        ranked.append((rank, row, hits, page))
        if acronyms and (len(head & native) >= 2 or (
            acronyms & hits and len(hits) >= 3 and phrases & _link_terms(body)[1]
        )):
            supported.add(row["id"])
    # Preserve an adequate short ranking. Prove the entire OCR source
    # before using a literal substring under its original page locator.
    if len(ranked) < 2 or len(set().union(*(r[2] for r in ranked))) < 2:
        for row in rows:
            if len(row["body"]) <= 1200 or not (page := _verified_page(row, policy)):
                continue
            if excerpt := _page_window(row["body"], topics):
                hits = topics & _words(excerpt)
                # A local method assertion outranks a mere list of the
                # same words in the examples or the introduction.
                method = bool(_METHOD.search(excerpt))
                rank = (0, len(hits) + int(method), method, -page, len(excerpt), row["id"])
                ranked.append((rank, {**row, "body": excerpt}, hits, page))
    ranked.sort(key=lambda item: item[0], reverse=True)
    # A translated heading can describe an evaluation metric. Prefer
    # explicit headings or prose explaining the user's acronym with an
    # adjacent query phrase. Leave independent body ranks undisturbed.
    if supported and ranked[0][0][0]:
        best_index = next(i for i, item in enumerate(ranked) if item[1]["id"] in supported)
        ranked.insert(0, ranked.pop(best_index))
    if ranked and ranked[0][0][0]:
        # The definition and a separate explanation often share a page.
        # Prefer a standalone passage to a lower-case column fragment.
        # A "where" clause after a display often defines its variables.
        # Break ties using overlap with the definition, then topic rank.
        _, anchor, _, page = ranked[0]
        context = _words(anchor["body"]) - {"the", "with", "for", "that", "from", "and", "are", "this"}

        def overlap(body: str) -> float:
            terms = _words(body)
            shared = context & terms
            return len(shared) / len(context | terms) if len(shared) >= 2 else 0.0

        ranked[1:] = sorted(ranked[1:], key=lambda it: (
            it[3] == page and not re.match(r"(?!where\b)[a-z]", it[1]["body"].lstrip()),
            overlap(it[1]["body"]) if it[3] == page else 0, it[0],
        ), reverse=True)
    # A highly ranked implementation paragraph can bury the objection
    # repeated in the appendix. Prefer only an unambiguous two-page claim
    # from this verified ranking. The second passage still needs its own
    # proof during qualification, after the primary slots are diversified.
    phrase = _title_phrase(name)
    asks_limit = re.search(r"조건|예외|한계|\b(?:conditions?|exceptions?|limitations?)\b", request.question, re.I)
    if (re.search(r"본문.*부록|\bmain text\b.*\bappendix\b", request.question, re.I)
            or (asks_limit and len(phrase.split()) >= 4 and phrase in f" {request.question.lower()} ")):
        focus = _link_terms(request.working_query)[0]
        cited = [(it[3], i, limits) for i, it in enumerate(ranked)
                 if (limits := _cited_limits(it[1]["body"], focus))]
        if len(cited) == 2:
            first, second = sorted(cited)
            # Use the same numeric veto as the subsequent source check.
            a, b = (_link_terms(ranked[i][1]["body"])[2] for _, i, _ in cited)
            if first[0] < second[0] and first[2] & second[2] and not (a and b and a.isdisjoint(b)):
                ranked.insert(0, ranked.pop(first[1]))
    best = ranked[:3]
    if len(best) < 2:
        return []
    if len(set().union(*(hits for _, _, hits, _ in best))) < 2:
        # Page-local context cannot crowd out the corroborating topic.
        extras = [item for item in ranked[3:] if item[2] - best[0][2]]
        if not extras:
            return []
        best[-1] = max(extras, key=lambda it: it[0])
    # A same-page evaluation may merely repeat the definition's terms.
    # Keep the definition and its exception. Only a unique second heading
    # with the same decision boundary can claim the redundant third slot.
    if (len(ranked) > 3 and best[0][0][0] and len({it[3] for it in best}) == 1
            and best[2][2] <= best[0][2] | best[1][2]
            and not _HEADING.match(last := best[2][1]["body"].strip())
            and not re.match(r"where\b", last, re.I) and not _CONDITION.search(last.lower())
            and (limit := _method_threshold(best[1][1]["body"], conditional=True))):
        number, support, subject = limit
        _, requested, numbers = _link_terms(request.working_query)
        primary_phrases = _link_terms(best[0][1]["body"])[1]
        alternatives = []
        for item in ranked[3:]:
            text = item[1]["body"].strip()
            if item[3] == best[0][3] or len(item[2]) < 2 or not (heading := _HEADING.match(text)):
                continue
            labels = _link_terms(heading[1])[1]
            if not labels or not labels <= requested or labels <= primary_phrases:
                continue
            boundary = _method_threshold(text[heading.end():])
            if (boundary and boundary[0] == number and len(support & boundary[1]) >= 2
                    and topics & boundary[1] and subject & boundary[2]):
                alternatives.append(item)
        if len(alternatives) == 1 and not numbers - {number}:
            best[-1] = alternatives[0]
    return [EvidenceItem(
        id=row["id"], artifact_id=row["id"], kind="source_span", source_span_ids=[row["id"]],
        title=(row["section_title"] if page == row["page_number"] else None) or name, text=row["body"],
    ) for _, row, _, page in best]


# Qualifiers may live in an appendix with none of the original question's
# vocabulary. Require a link to the visible rule itself, not the query or
# the section title. Bare years, page numbers and citation numbers do not
# identify a decision boundary.
_CONDITION = re.compile(
    r"\b(?:if|unless|otherwise|except(?:ion)?|only (?:if|when|include|keep)|in which case|fails?|cannot|"
    r"not (?:reach|meet|exceed|hold|exist|converge|satisfy|apply|enough)|"
    r"special case|degenerate case|degeneracy|undefined|limitations|limitation (?:of|is)|difficulty|drawback|"
    r"may (?:lead|cause)|must be .{1,50} to|leads? to overly|results? in significant)\b",
)
_COMPARISON = re.compile(
    r"\bexcept(?:ion)?\b.*?(?:et al\.|\[\d+\])|\[\d+\].*?\bexception\b|^compared (?:with|to)\b", re.I,
)
_EXPLICIT = re.compile(
    r"\b(?:unless|except(?:ion)?|only (?:if|when)|special case|degeneracy|degenerate case|limitations?|"
    r"results? in significant|leads? to overly)\b", re.I,
)
_REFERENCE = re.compile(
    r"(?:\b(?:fig(?:ure)?|tab(?:le)?|sec(?:tion)?|chapter|eq(?:uation)?|algorithm|result)\.?|§)\s*\(?\d+\.\d+"
    r"|\d+\.\d+\s*[-–(]\s*_?p_?\.?\s*\d+|[\[(]\d+\.\d+[\])]", re.I,
)
_DECIMAL = re.compile(r"(?<![\w.])[-+]?\d+\.\d+%?(?!\w|\.\d)")
_FILLER = (_GENERIC - _words("previous")) | _words(
    "applicable approach calculation case consider different each equation example figure given "
    "instead into its last must not only same section since should then there thus use value will "
    "let may one two three our also due problem first second following number shown however tab but"
)


def _link_terms(text: str) -> tuple[set[str], set[str], set[str]]:
    # Keep a phrase only if its words are adjacent in the actual paragraph.
    # Splitting a hyphenated compound should not erase the phrase.
    words = [_stem(w) for w in re.findall(r"[^\W_]+", text.lower())]
    terms = {w for w in words if len(w) >= 3 and not w.isdecimal()} - _FILLER
    phrases = {a + " " + b for a, b in zip(words, words[1:]) if a in terms and b in terms}
    numbers = set(_DECIMAL.findall(_REFERENCE.sub("", text))) if _DECIMAL.search(text) else set()
    return terms, phrases, numbers


def allows_qualification(request: QueryRequest) -> bool:
    # A fallback ranking may already respect a page, literal or exclusion.
    # Do not reintroduce an excluded passage through the independent scan.
    return not (_CONSTRAINED.search(request.question) or _CONSTRAINED.search(_method_terms(request)))


_CITATION_LABEL = re.compile(r"^\s*[-*]?\s*\[(?:\d+|[a-z][\w .,-]{0,50}\d{2,4}[a-z]?)\]", re.M)


def _condition_excerpts(body: str) -> Iterator[str]:
    # A fallback PDF page can be much larger than one passage. Test only
    # the condition-bearing sentence. A distant caption or table in the same
    # span must not provide its technical terms or numeric threshold.
    lower = body.lower()
    if not _CONDITION.search(lower) or classify_span_loss(body):
        return
    # Reject citation labels before splitting off the title from its authors.
    if _CITATION_LABEL.search(lower):
        return
    if len(body) <= 1200 and (_NON_PROSE.match(body.strip()) or secondary_passage(body)):
        return
    if "watermark" in lower or "Start of picture text" in body or "```" in body:
        return
    for sentence in re.split(r"(?<=[.?!])\s+(?=[A-Z])", body):
        text = sentence.strip()
        if not 40 <= len(text) <= 640:
            continue
        lower = text.lower()
        # A trailing "if" often describes an ordinary processing step.
        # Require a leading condition or an independent limitation cue.
        cue = _CONDITION.search(lower)
        if not cue or (cue[0] == "if" and not lower.startswith(("if ", "when "))
                       and not _CONDITION.search(lower, cue.end())):
            continue
        if (not _COMPARISON.search(text) and "if and only if" not in lower
                and text.count("=") < 3 and not re.search(r"[a-z]-\s+[a-z]", text)
                and not any(_NON_PROSE.match(line.strip()) for line in text.splitlines())
                and not secondary_passage(text)):
            yield text


def _method_threshold(text: str, *, conditional: bool = False) -> tuple[str, set[str], set[str]] | None:
    # Match a single unitless decimal at a clause boundary. A technical
    # phrase in another sentence must not validate an unrelated measurement.
    if not _DECIMAL.search(text):
        return None
    clean = _REFERENCE.sub("", text)
    matches = list(_DECIMAL.finditer(clean))
    if len(matches) != 1:
        return None
    value = matches[0]
    if value[0].endswith("%") or clean[value.end():value.end() + 1] not in ",.;:":
        return None
    sentences = _condition_excerpts(clean) if conditional else re.split(r"(?<=[.?!])\s+(?=[A-Z])", clean)
    for sentence in sentences:
        # A version token can contain the digits of a measurement elsewhere
        # in the paragraph. Check the decimal and its own governing verb.
        decimal = _DECIMAL.search(sentence)
        if not decimal:
            continue
        predicate = re.search(
            r"\b(?:reach(?:es|ed)?|meets?|met|exceed(?:s|ed)?|cross(?:es|ed)?|"
            r"(?:falls?|drops?) below|threshold (?:of|at))\s+$", sentence[:decimal.start()], re.I,
        )
        if not predicate:
            continue
        # Performance can reach the same value as a decision boundary.
        # Require a shared subject in the local clause before the verb.
        clause = re.split(r"[,;:]|\b(?:and|but|while|where)\b", sentence[:predicate.start()], flags=re.I)[-1]
        subject = " ".join(clause.split()[-6:])
        if not re.search(r"\b(?:accuracy|precision|recall|AUC|F1|PSNR|SSIM|latency|runtime)\b", subject, re.I):
            return value[0], _link_terms(sentence)[0], _link_terms(subject)[0]
    return None


def _with_premise(body: str, excerpt: str) -> str:
    # An anaphoric explanation can omit what failed. Retain only adjacent
    # source prose, without scoring that context as part of the match.
    start = body.find(excerpt)
    if start and re.match(r"(?:Because|Unless|Analogously|However, this)\b", excerpt):
        prev = re.split(r"(?<=[.?!])\s+(?=[A-Z])", body[:start].rstrip())[-1]
        if prev and not _NON_PROSE.match(prev) and not secondary_passage(prev):
            start = body.rfind(prev, 0, start)
    end = body.find(excerpt) + len(excerpt)
    following = body[end:].lstrip()
    if following.startswith(("Therefore,", "Consequently,")):
        # Keep references and examples such as "Tab. 3, i.e. A and B".
        consequence = re.split(r"(?<=[.?!])(?<!\b\w\.\w\.)\s+(?=[A-Z])|\n", following, maxsplit=1)[0]
        end = len(body) - len(following) + len(consequence)
    return body[start:end] if end - start <= 640 else excerpt


def _cited_limits(text: str, topics: set[str]) -> set[tuple[str, str, str]]:
    # An appendix can restate a negative claim using different vocabulary.
    # Require a single in-sentence citation, matching predicate and shared
    # subject. Each sentence must independently support a second query term.
    limits: set[tuple[str, str, str]] = set()
    if "[" not in text or "not " not in text.lower():
        return limits
    for sentence in _condition_excerpts(text):
        # A singleton beside a citation group or range does not disambiguate
        # which work made the claim. Count every bracket before extracting it.
        ref = re.search(r"\[\d{1,3}\]", sentence)
        if not ref or sentence.count("[") != 1 or sentence.count("]") != 1:
            continue
        for cue in _CONDITION.finditer(sentence.lower()):
            if cue[0].startswith("not "):
                support = (_link_terms(sentence)[0] & topics) - _words(cue[0])
                if len(support) >= 2:
                    limits.update((ref[0], cue[0], term) for term in support)
    return limits


# A retrieval can start at a failure case, leaving no method statement
# to qualify. Prefer direct descriptions of the operation over generic
# contribution lists or co-occurrences in discussion and evaluation.
_METHOD = re.compile(
    r"\b(?:we (?:(?:have|also|thus) )?(?:develop(?:ed)?|incorporate|apply|initialize|derive|define|construct)"
    r"|allows? [^.]{1,90}?to be (?:reconstructed|computed|estimated|recovered))\b", re.I,
)
_MINIMUM = re.compile(r"\b(?:at least|minimum(?: number)? of(?: just)?)\s+", re.I)
_CARDINALS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_COUNT = re.compile(r"(?<![.,/\w+-])(\d+|" + "|".join(_CARDINALS) + r")\s+([a-z]{3,}(?:(?:\s+|-)[a-z]+)*)", re.I | re.ASCII)
_COMPOUND_NUMBER = re.compile(
    r"(?:\d[ ,./]+|\b(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)"
    r"\s+(?:and\s+)?)$", re.I,
)


def qualification_terms(request: QueryRequest) -> str:
    # The original count takes priority over a paraphrased unit. Change
    # only the method comparison, never the search, constraints or route.
    query = request.working_query
    units = {"영상": "images", "이미지": "images", "카메라": "cameras", "물체": "objects",
             "시점": "views", "직선": "lines", "점": "points"}
    numerals = "한 두 세 네 다섯 여섯 일곱 여덟 아홉 열".split()
    bounds = re.findall(r"(?<![\w.,/+\-])([1-9]\d{0,5}|" + "|".join(numerals) + r")\s+("
                        + "|".join(units) + r")\s+이상(?=으로|의|이|인|\W|$)", request.question)
    if len(bounds) != 1:
        return query
    raw, unit = bounds[0]
    value = int(raw) if raw.isdecimal() else numerals.index(raw) + 1
    # A single distinct translated lower bound can be replaced safely.
    # Do not merge constraints from different experiments or quantities.
    if len(re.findall(r"\bat least\b|\bor more\b", query, re.I)) > 1:
        return query
    number = f"(?:{value}|{_CARDINALS[value]})" if value < len(_CARDINALS) else str(value)
    translated = rf"\b(?:at least\s+{number}|{number}\s+or more)\s+(?:" + "|".join(units.values()) + r")\b"
    corrected = re.sub(translated, "", query, flags=re.I)
    return f"{corrected}. at least {value} {units[unit]}"


def _counts(text: str) -> set[tuple[int, str]]:
    # Compare the entire counted phrase up to a clause boundary.
    # The first word alone can be a modifier of an unrelated unit.
    text = re.sub(r"(?:\b(?:section|sec|chapter|equation|eq)\.?|§)\s*\d+\b", "", text.lower())
    # "Three or more sensors" and "at least three sensors" have
    # the same lower bound. Preserve the complete phrase and modifiers.
    text = re.sub(r"\s+or more\s+", " ", text)
    found = set()
    for match in _COUNT.finditer(text):
        n, phrase = match.groups()
        if len(n) > 12 or _COMPOUND_NUMBER.search(text[:match.start()]):
            continue
        # Collapse PDF spacing on the comparison copy alone. The source
        # excerpt and its offsets must keep the original line wrapping.
        phrase = " ".join(phrase.split())
        unit = re.split(r"\s+(?:for|to|of|on|from|in|with|are|is|can|must|and|or|fewer|more|than)\b", phrase)[0]
        found.add((int(n) if n.isdecimal() else _CARDINALS.index(n), unit))
    return found


_BOILERPLATE = _words(
    "training validation test data dataset evaluation experimental setup implementation detail "
    "baseline settings additional information supplementary material performance comparison"
)


def _method_claim(
    body: str, topics: set[str], counts: set[tuple[int, str]], support: set[str],
    witnesses: list[tuple[set[str], set[str]]],
) -> tuple[tuple[bool, int, int], str] | None:
    # Most paragraphs do not describe an operation. Avoid an extra
    # pattern scan of every page in a long document for this case.
    lower = body.lower()
    if not (counts and ("minimum" in lower or "at least" in lower)):
        if not ("we " in lower or "allow" in lower) or not _METHOD.search(body):
            return None
    if (_NON_PROSE.match(body.strip()) or secondary_passage(body) or _CITATION_LABEL.search(lower)
            or "Start of picture text" in body or "```" in body or "watermark" in lower):
        return None
    # Require support inside the assertion itself. A short paragraph can
    # retain a premise or the operation's purpose. For OCR page dumps keep
    # just the local statement and any formula it introduces.
    # A figure may precede a real section in OCR page dumps. Only
    # resume after a numbered heading, and never include caption text.
    captions = list(_CAPTION.finditer(body))
    if captions:
        heading = re.search(r"(?m)^\d+(?:\.\d+)+\s+[A-Z]", body[captions[-1].end():])
        if not heading:
            return None
        body = body[captions[-1].end() + heading.start():]
    best = None
    tied = False
    for sentence in re.split(r"(?<=[.?!])\s+(?=[A-Z0-9])", body):
        if (not 40 <= len(sentence) <= 900 or _NON_PROSE.match(sentence.strip())
                or re.search(r"-\s*\n|•", sentence) or _COMPARISON.search(sentence)):
            continue
        minimum = _MINIMUM.search(sentence)
        if minimum:
            count = _COUNT.match(sentence, minimum.end())
            # Search terms may continue past the unit. The full unit
            # in the paper must occur before those extra query terms.
            if not count or not any(
                n == value and (query + " ").startswith(unit + " ")
                for value, unit in _counts(count[0]) for n, query in counts
            ):
                continue
        elif not _METHOD.search(sentence):
            continue
        words, pairs, _ = _link_terms(sentence)
        local = words & topics
        shared = words & support
        if len(shared) < 3 or not (shared - topics):
            continue
        text = body.strip() if len(body) <= 900 else sentence.strip()
        terms = _link_terms(text)[0]
        # With just one topical word in the clause require two more in
        # its immediate context, or a matching quantity and counted noun.
        if not (local & support) or (not minimum and len(local) < 2 and len(topics & terms) < 3):
            # Translation can keep the observation but paraphrase the
            # method. Require independent technical phrases in this
            # sentence, one unique to each on-topic primary paragraph.
            if minimum or not any(
                len(words & left) >= 3 and len(words & right) >= 3
                and (pairs & (a - b)) and (pairs & (b - a))
                for i, (left, a) in enumerate(witnesses) for right, b in witnesses[i+1:]
            ):
                continue
        score = (bool(minimum), len(local), len(terms & support))
        if best is None or score > best[0]:
            best = (score, text)
            tied = False
        elif score == best[0] and text != best[1]:
            tied = True
    if tied:
        return None
    # The same unreadable-text veto is needed only on actual nominations.
    return None if best and classify_span_loss(body) else best


def _verified_rows(
    conn: sqlite3.Connection, ids: list[str], policy: CurationPolicy | None,
) -> dict[str, tuple[sqlite3.Row, int]]:
    rows = conn.execute(
        f"""SELECT {_FIELDS}, s.source_id, s.toc_id, s.page_number, s.section_title AS original_heading,
                   src.content_hash AS source_hash, d.provenance_json
            {_SOURCES} {_DOCUMENT}
            WHERE s.id IN ({','.join('?' for _ in ids)}) AND src.file_type='pdf'
              AND s.span_type='paragraph' AND d.doc_id='DOC-source_span-'||s.id""", tuple(ids),
    )
    found = {}
    for row in rows:
        if not (page := _verified_page(row, policy)):
            continue
        proof = _loads_obj(row["provenance_json"])
        if (proof.get("source_span_ids") == [row["id"]]
                and proof.get("record_id", row["id"]) == row["id"]
                and proof.get("record_type", "source_span") == "source_span"
                and proof.get("span_type", "paragraph") == "paragraph"
                and proof.get("relpath", row["relpath"]) == row["relpath"]):
            found[row["id"]] = row, page
    return found


def qualifying_passage(
    path: Path, anchors: list[EvidenceItem], policy: CurationPolicy | None, query: str = "",
    ranked: dict[str, EvidenceItem] | None = None, earlier: list[EvidenceItem] | None = None,
) -> tuple[str, EvidenceItem] | None:
    """Return a qualification and optionally collect one independent earlier method."""
    direct = {it.id: it.text for it in anchors[:3] if it.source_span_ids == [it.id]
              and it.evidence_status == "ok" and it.truth_status != "derived" and it.text.strip()}
    if not direct:
        return None
    topics = _link_terms(query)[0]
    displayed = [re.sub(r"[\s_*]+", "", it.text.lower()) for it in anchors]
    with db.connect(path) as conn:
        conn.execute("BEGIN")
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))

        # A clipped search hit must be an exact substring of this revision.
        # Keep work bounded to the leading paper, even on a mixed-source route.
        proven = _verified_rows(conn, list(direct), policy)
        rules = {key: _link_terms(text) for key, text in direct.items()
                 if key in proven and text in proven[key][0]["body"]
                 and not _NON_PROSE.match(text) and not secondary_passage(text)}
        if not rules:
            return None
        first = proven[next(iter(rules))][0]
        try:
            _validate_relative(first["current_path"])
        except ValueError:
            return None
        source = first["source_id"]
        limits = {key: _cited_limits(direct[key], topics) for key in rules}
        has_limits = any(limits.values())
        # A complete exception can already be in the primary ranking.
        # Keep checking shared thresholds, but avoid adding a weaker
        # limitation on a different subject in that case.
        covered = any(
            (numbers and _CONDITION.search(direct[key].lower()))
            or (len(topics & words) >= 2 and _EXPLICIT.search(direct[key]))
            for key, (words, _, numbers) in rules.items() if proven[key][0]["source_id"] == source
        )
        # A different exception on the next page can mask a rule split
        # mid-parenthesis. A clipped preview must reach the actual paragraph
        # end. Only a matching initial fragment can close it on the next page.
        unfinished = {
            key for key in rules if covered and proven[key][0]["body"].rstrip().endswith(direct[key].rstrip())
            and re.search(r"\([^()]{1,120}$", direct[key].rstrip())
        }
        # The correlated code check for every row would scale quadratically
        # on books. Nominate with cheap text reads, then prove the finalists
        # under this same snapshot. Do not infer uniqueness on partial scans.
        rows = conn.execute(
            """SELECT record_id,body FROM search_documents
               WHERE source_id=? AND record_type='source_span' AND length(body) BETWEEN 40 AND 8192
               LIMIT 10001""", (source,),
        )
        # Use only visible same-source terms to support a complementary
        # method and reuse the bounded condition scan and snapshot.
        support: set[str] = set()
        last_page = 0
        for k, (terms, _, _) in rules.items():
            if proven[k][0]["source_id"] == source:
                support.update(terms)
                last_page = max(last_page, proven[k][1])
        # Experimental boilerplate cannot corroborate a paraphrase.
        witnesses = [
            (words - _BOILERPLATE, {p for p in pairs if _BOILERPLATE.isdisjoint(p.split())})
            for key, (words, pairs, _) in rules.items()
            if proven[key][0]["source_id"] == source and len(words & topics) >= 2
        ]
        counts = _counts(query)
        if not counts and not re.search(r"\d|\b(?:" + "|".join(_CARDINALS) + r")\b", query, re.I):
            # If the translation omitted a quantity, a verified original
            # may itself state it. Never infer it from a bare number,
            # conflicting lower bounds or an unrelated paper.
            bounds = {
                unit for key in rules if proven[key][0]["source_id"] == source
                for marker in _MINIMUM.finditer(direct[key])
                if (counted := _COUNT.match(direct[key], marker.end()))
                for unit in _counts(counted[0])
            }
            if len(bounds) == 1:
                counts = bounds
        claims = []
        matches = []
        for n, (key, body) in enumerate(rows):
            if n >= 10000:
                return None
            # A current but clipped primary can itself omit the earlier
            # assertion. Only consider a single bounded, intact paragraph.
            if key in direct and (key not in rules or len(body) > 1200 or body.strip() == direct[key].strip()):
                continue
            if earlier is not None and len(topics) >= 2:
                claim = _method_claim(body, topics, counts, support, witnesses)
                if claim and (key not in direct or claim[1] not in direct[key]):
                    claims.append((claim[0], key, body if key in direct else claim[1]))
            if key in direct:
                continue
            for excerpt in _condition_excerpts(body):
                terms, phrases, numbers = _link_terms(excerpt)
                focus = len(topics & terms)
                cited = _cited_limits(excerpt, topics) if has_limits else set()
                for anchor, (words, pairs, thresholds) in rules.items():
                    shared = len(words & terms)
                    repeated = bool(cited & limits[anchor])
                    if proven[anchor][0]["source_id"] != source or (shared < 3 and not repeated):
                        continue
                    threshold = bool(numbers & thresholds)
                    phrase = len(phrases & pairs)
                    if not threshold:
                        if not (phrase or repeated) or (numbers and thresholds) or focus < min(len(topics), 2):
                            continue
                        if covered and not (anchor in unfinished and phrase and body.lstrip().startswith(excerpt)
                                            and re.match(r"[a-z][^()]{0,119}\)", excerpt)
                                            and _EXPLICIT.search(excerpt)):
                            continue
                    clean = re.sub(r"[\s_*]+", "", excerpt.lower())
                    if any(clean in shown for shown in displayed):
                        continue
                    # A direct exception outranks a descriptive limitation
                    # that repeats more of the method's vocabulary.
                    explicit = bool(_EXPLICIT.search(excerpt))
                    matches.append(((threshold, focus, explicit, phrase, shared), key, anchor, excerpt))
        # A tie between genuinely different passages cannot be resolved
        # by source order. Each accepted excerpt keeps its own physical page.
        best = sorted(matches, key=lambda item: item[0], reverse=True)[:9]
        if len(best) == 9:
            best = [item for item in best if item[0] > best[8][0]]
        candidates = _verified_rows(conn, [key for _, key, _, _ in best], policy) if best else {}
        winner = None
        for score, key, anchor, excerpt in best:
            if key not in candidates:
                continue
            row, page = candidates[key]
            if (row["source_id"] != source or page == proven[anchor][1]
                    or (covered and not score[0] and page != proven[anchor][1] + 1)
                    or excerpt not in row["body"] or excerpt in direct[anchor]):
                continue
            if winner:
                if score == winner[0] and (key, excerpt) != (winner[1], winner[3]):
                    winner = None
                    break
                continue
            winner = score, key, anchor, excerpt
        # A verified later condition may be the first evidence outside
        # the abstract. A tie supplies no usable page boundary.
        if winner:
            last_page = max(last_page, candidates[winner[1]][1])
        # Never label a method claim as an exception. Require a distinct
        # earlier physical page and abstain on a tie or failed verification.
        if earlier is not None and claims and last_page > 1:
            # A summary after the limitation is ineligible even if its
            # vocabulary ranks first. Check page order before comparing
            # scores and abstain when the bounded scan cuts through a tie.
            claims.sort(key=lambda hit: hit[0], reverse=True)
            if len(claims) > 8:
                claims = [hit for hit in claims[:8] if hit[0] > claims[8][0]]
            verified = _verified_rows(conn, [hit[1] for hit in claims], policy) if claims else {}
            eligible = [hit for hit in claims if hit[1] in verified and verified[hit[1]][1] < last_page]
            if eligible and (len(eligible) == 1 or eligible[0][0] != eligible[1][0]):
                _, key, text = eligible[0]
                row, page = verified[key]
                if row["source_id"] == source and text in row["body"]:
                    existing = ranked.get(key) if ranked else None
                    if existing and text in existing.text and existing.text in row["body"]:
                        text = existing.text
                    earlier.append(EvidenceItem(
                        id=key, artifact_id=key, kind="source_span", source_span_ids=[key],
                        title=(row["section_title"] if page == row["page_number"] else None) or row["current_path"],
                        text=text,
                    ))
        if not winner:
            return None
        _, key, anchor, excerpt = winner
        row, page = candidates[key]
        # Reuse richer ranked prose only after verifying the entire preview
        # against this revision. A clipped hit can miss the actual exception.
        text = _with_premise(row["body"], excerpt)
        existing = ranked.get(key) if ranked else None
        compact = None
        if existing and text != existing.text and text in existing.text and existing.text in row["body"]:
            compact = (anchor, text)
            text = existing.text
        # The earlier claim may share this exact source span with the
        # condition. Keep both under one locator and fall back to the
        # condition if the combined contiguous quote does not fit.
        if earlier and earlier[0].id == key and text != earlier[0].text and text in earlier[0].text:
            compact = compact or (anchor, text)
            text = earlier[0].text
        return anchor, EvidenceItem(
            id=key, artifact_id=key, kind="source_span", source_span_ids=[key],
            title=(row["section_title"] if page == row["page_number"] else None) or row["current_path"],
            text=text, compact_condition=compact,
        )


def named_limits(
    path: Path, request: QueryRequest, policy: CurationPolicy | None, prefix: list[EvidenceItem],
) -> list[EvidenceItem]:
    """Recover independent original passages, never an inferred exception label."""
    # An explicit question about failure can rank an implementation heading
    # ahead of both the mitigation and its limits. A relaxed minimum needs
    # stronger evidence: the same count and the complete unit in both rules.
    fail = re.search(r"실패|\bfail(?:s|ure|ures)?\b", request.question, re.I)
    counts = _counts(request.working_query)
    if (request.source_key or request.is_knowledge_question is False
            or request.knowledge_mode not in ("research", "discovery") or not allows_qualification(request)
            or not (fail or counts and re.search(r"조건|최소|\b(?:fewer|minimum|conditions?)\b", request.question, re.I))):
        return []
    direct = {i.id: i.text for i in prefix if i.evidence_status == "ok" and i.truth_status != "derived"
              and i.source_span_ids == [i.id] and i.text.strip()}
    if not direct:
        return []
    with db.connect(path) as conn:
        conn.execute("BEGIN")
        paper = _paper(conn, request.question, policy)
        if not paper:
            return []
        source, name = paper
        title = _words(Path(name).stem)
        topics = _link_terms(request.working_query)[0] - title - {"failure", "fail", "condition"}
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        anchors = _verified_rows(conn, list(direct), policy)
        visible = {k: direct[k] for k, (r, _) in anchors.items()
                   if r["source_id"] == source and direct[k] in r["body"]}
        if not visible:
            return []
        support = title | _link_terms(" ".join(visible.values()))[0]
        # Score only short, complete assertions. A neighboring caption,
        # table, or disconnected clause must not provide the missing terms.
        rows = conn.execute(
            """SELECT record_id,body FROM search_documents WHERE source_id=?
               AND record_type='source_span' AND length(body) BETWEEN 40 AND 1200 LIMIT 1025""", (source,),
        ).fetchall()
        if len(rows) > 1024:
            return []
        methods: dict[str, set[str]] = {}
        limits: dict[str, set[str]] = {}
        pairs: list[tuple[str, str]] = []
        for key, body in rows:
            lower = body.lower()
            if fail and "failure" not in lower and not _METHOD.search(body):
                continue
            if not fail and "requirement" not in lower:
                continue
            if (secondary_passage(body) or _NON_PROSE.match(body.strip()) or _CITATION_LABEL.search(body)
                    or _COMPARISON.search(body) or "Start of picture text" in body or "~~~" in body
                    or "```" in body or "watermark" in lower
                    or _CAPTION.search(body)):
                continue
            first, *rest = re.split(r"(?<=[.?!])\s+(?=[A-Z])", body, maxsplit=2)
            if fail:
                # The premise may precede the intervention by one sentence.
                # The same requested cause must be in both premises and
                # separately supported by the title or a visible primary.
                focus = _link_terms(first)[0] & topics
                nearby = first + " " + (rest[0] if rest else "")
                corroboration = _link_terms(nearby)[0] & support
                if not focus or not corroboration or len(corroboration | focus) < 2:
                    continue
                if (re.search(r"\b(?:induces?|causes?|leads? to|results? in) failures?\b", first, re.I)
                        and not re.search(r"\b(?:no|not|never|cannot|unlikely)\b", first, re.I)):
                    limits[key] = focus
                elif _METHOD.search(first) or (
                    rest and re.match(r"(?:To |Thus,|Hence,|Therefore,)", rest[0]) and _METHOD.search(rest[0])
                ):
                    methods[key] = focus
            elif match := re.search(r"\b(?:overcome|relax) the minim(?:al|um) requirement of\s+", first, re.I):
                # Compare only the quantity governed by the predicate.
                count = _COUNT.match(first, match.end())
                if count and (units := _counts(count[0])) and any(
                    n == value and (query + " ").startswith(unit + " ")
                    for n, query in counts for value, unit in units
                ) and topics & _link_terms(first[:match.start()])[0]:
                    for k, text in visible.items():
                        for minimum in _MINIMUM.finditer(text):
                            if (c := _COUNT.match(text, minimum.end())) and _counts(c[0]) == units:
                                pairs.append((k, key))
        pairs.extend((a, b) for a in methods for b in limits if methods[a] & limits[b])
        if len(pairs) != 1:
            return []
        pair = pairs[0]
        verified = _verified_rows(conn, list(pair), policy)
        if len(verified) != 2 or verified[pair[0]][1] >= verified[pair[1]][1]:
            return []
        result = []
        for key in pair:
            row, page = verified[key]
            if row["source_id"] != source or classify_span_loss(row["body"]):
                return []
            if key not in direct:
                result.append(EvidenceItem(
                    id=key, artifact_id=key, kind="source_span", source_span_ids=[key], text=row["body"],
                    title=(row["section_title"] if page == row["page_number"] else None) or row["current_path"],
                ))
        return result
