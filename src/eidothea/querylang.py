"""One query language for every source: the arXiv syntax the probe sets are written in.

A probe such as ``(abs:"flow matching" OR abs:diffusion) AND abs:robot* ANDNOT abs:LLM`` is parsed once
into a small tree, then

* translated for other search APIs (``to_openalex``, ``to_semantic_scholar``, ``to_europepmc``), and
* evaluated locally on any title + abstract (``matches``), so papers found by OpenAlex, a venue
  scan, citation snowballing or an import get the same probe tags as papers found on arXiv.

Fields: ``abs:``, ``ti:``, ``all:`` and bare terms match title + abstract; ``cat:`` matches arXiv
categories when known; ``au:`` is ignored outside arXiv. ``*`` is a prefix wildcard. Adjacent terms
are combined with AND, as arXiv does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Term:
    field: str      # abs, ti, all, cat, au
    text: str       # lowercased word or phrase, may end with *


@dataclass(frozen=True)
class And:
    parts: tuple


@dataclass(frozen=True)
class Or:
    parts: tuple


@dataclass(frozen=True)
class Not:
    part: object


_TOKEN = re.compile(r'\s*(\(|\)|ANDNOT\b|AND\b|OR\b|NOT\b|(?:[a-z]+:)?"[^"]*"|[^\s()]+)')


def _tokens(q: str) -> list[str]:
    out, pos = [], 0
    while pos < len(q):
        m = _TOKEN.match(q, pos)
        if not m or not m.group(1):
            break
        out.append(m.group(1))
        pos = m.end()
    return out


@lru_cache(maxsize=4096)
def parse(query: str):
    toks = _tokens(query)
    pos = 0

    def peek() -> str | None:
        return toks[pos] if pos < len(toks) else None

    def take() -> str:
        nonlocal pos
        pos += 1
        return toks[pos - 1]

    def or_expr():
        parts = [and_expr()]
        while peek() == "OR":
            take()
            parts.append(and_expr())
        return parts[0] if len(parts) == 1 else Or(tuple(parts))

    def and_expr():
        parts = [unary()]
        while peek() not in (None, ")", "OR"):
            if peek() == "AND":
                take()
                parts.append(unary())
            elif peek() == "ANDNOT":
                take()
                parts.append(Not(unary()))
            else:
                parts.append(unary())      # adjacency means AND
        return parts[0] if len(parts) == 1 else And(tuple(parts))

    def unary():
        if peek() == "NOT":
            take()
            return Not(unary())
        if peek() == "(":
            take()
            e = or_expr()
            if peek() == ")":
                take()
            return e
        tok = take()
        m = re.fullmatch(r'(?:([a-z]+):)?"?(.*?)"?', tok)
        field, text = (m.group(1) or "all"), m.group(2)
        return Term(field, text.lower())

    return or_expr() if toks else And(())


# --------------------------------------------------------------------------------------------- local match

@lru_cache(maxsize=8192)
def _term_regex(text: str) -> re.Pattern:
    words = [re.escape(w) for w in text.split()]
    if words and words[-1].endswith(r"\*"):
        words[-1] = words[-1][:-2] + r"\w*"
        tail = ""
    else:
        tail = r"(?:s|es)?(?![\w])"     # arXiv stems: "robot" also finds "robots"
    return re.compile(r"(?<![\w])" + r"[\s\-]+".join(words) + tail)


def matches(query, text: str, categories: str = "") -> bool:
    """Does ``text`` (title + abstract, any case) satisfy the arXiv-style ``query``?"""
    node = parse(query) if isinstance(query, str) else query
    low = text.lower()
    cats = categories.lower()

    def ev(n) -> bool:
        if isinstance(n, Term):
            if n.field == "au":
                return True
            if n.field == "cat":
                return not cats or _term_regex(n.text.replace(".", r".")).search(cats) is not None
            return _term_regex(n.text).search(low) is not None
        if isinstance(n, And):
            return all(ev(p) for p in n.parts)
        if isinstance(n, Or):
            return any(ev(p) for p in n.parts)
        return not ev(n.part)

    return ev(node)


# ----------------------------------------------------------------------------------------------- translate

def _simplify(n, keep):
    """Drop terms a target cannot express (``keep(term)`` false), keeping the query's meaning as close as
    possible: a dropped term counts as 'true', so it vanishes from an AND and makes an OR unconstrained."""
    if isinstance(n, Term):
        return n if keep(n) else None
    if isinstance(n, And):
        parts = [p for p in (_simplify(x, keep) for x in n.parts) if p is not None]
        return None if not parts else parts[0] if len(parts) == 1 else And(tuple(parts))
    if isinstance(n, Or):
        parts = [_simplify(x, keep) for x in n.parts]
        return None if any(p is None for p in parts) else Or(tuple(parts))
    inner = _simplify(n.part, keep)
    return None if inner is None else Not(inner)


def _render(n, *, AND: str, OR: str, NOT: str, term) -> str:
    if isinstance(n, Term):
        return term(n)
    if isinstance(n, Not):
        return f"{NOT}{_render(n.part, AND=AND, OR=OR, NOT=NOT, term=term)}"
    sep = AND if isinstance(n, And) else OR
    inner = sep.join(_render(p, AND=AND, OR=OR, NOT=NOT, term=term) for p in n.parts)
    return f"({inner})"


def _text_terms(n: Term) -> bool:
    return n.field in ("abs", "ti", "all")


_ENDINGS = ("", "s", "e", "es", "ed", "ing", "ion", "ions", "or", "ors", "al", "y", "ies", "t", "ce", "cy", "ity")


def _quoted(t: Term, wildcard: bool) -> str:
    """A term for the target; without wildcard support, ``stem*`` becomes an OR of common endings."""
    def q(text: str) -> str:
        return f'"{text}"' if " " in text or "-" in text else text

    if wildcard or not t.text.endswith("*"):
        return q(t.text)
    stem = t.text[:-1]
    forms = [q(stem + e) for e in _ENDINGS if len((stem + e).split()[-1]) >= 3]
    return forms[0] if len(forms) == 1 else "(" + " OR ".join(dict.fromkeys(forms)) + ")"


def to_openalex(query: str) -> str:
    """Boolean search for OpenAlex ``title_and_abstract.search`` (no wildcards: OpenAlex stems words)."""
    node = _simplify(parse(query), _text_terms)
    return "" if node is None else _render(node, AND=" AND ", OR=" OR ", NOT="NOT ",
                                           term=lambda t: _quoted(t, wildcard=False))


def to_semantic_scholar(query: str) -> str:
    """Semantic Scholar bulk search syntax: ``+`` AND, ``|`` OR, ``-`` NOT, ``*`` prefix wildcard."""
    node = _simplify(parse(query), _text_terms)
    return "" if node is None else _render(node, AND=" + ", OR=" | ", NOT="-",
                                           term=lambda t: _quoted(t, wildcard=True))


def to_europepmc(query: str) -> str:
    node = _simplify(parse(query), _text_terms)
    return "" if node is None else _render(node, AND=" AND ", OR=" OR ", NOT="NOT ",
                                           term=lambda t: _quoted(t, wildcard=True))


def keywords(query: str) -> str:
    """The query's positive words and phrases, for sources with plain keyword search (Crossref, Scholar)."""
    out: list[str] = []

    def walk(n, negated=False):
        if isinstance(n, Term):
            if not negated and _text_terms(n):
                text = n.text.rstrip("*")
                out.append(f'"{text}"' if " " in text or "-" in text else text)
        elif isinstance(n, Not):
            walk(n.part, True)
        else:
            for p in n.parts:
                walk(p, negated)

    walk(parse(query))
    return " ".join(dict.fromkeys(out))
