"""Check a summary against the paper: every quote must be in the text, every number in a claim too.

This is mechanical, not a judgement. It catches invented quotes, misquoted passages and numbers that
appear nowhere in the paper. It cannot catch a claim that misreads a passage it quotes correctly, so
a verified summary tells you what to read; it does not replace reading.
"""

from __future__ import annotations

import re
import unicodedata

_TRANSLATE = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                            "\u2212": "-", "\u00a0": " ", "\u00ad": "", "\ufb01": "fi", "\ufb02": "fl"})
_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?:\.\d+)?")


def normalize(text: str) -> str:
    """Lowercase, NFKC, plain quotes and dashes, LaTeX math markers dropped, whitespace collapsed."""
    t = unicodedata.normalize("NFKC", text).translate(_TRANSLATE).lower()
    t = re.sub(r"(\w)-\s+(\w)", r"\1\2", t)        # hyphenated line breaks
    t = t.replace("$", " ")
    return re.sub(r"\s+", " ", t).strip()


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", text)


class Paper:
    """The paper's text prepared once for many checks."""

    def __init__(self, text: str) -> None:
        self.norm = normalize(text)
        words = _words(self.norm)
        self.grams = {tuple(words[i:i + 4]) for i in range(len(words) - 3)}
        self.numbers = {canonical_number(n) for n in _NUMBER.findall(self.norm)}

    def quote_support(self, quote: str) -> tuple[str, float]:
        """``exact`` (verbatim after normalisation), ``close`` (>= 85 % of its 4-word runs), or ``none``."""
        q = normalize(quote).strip(' ."\'')
        if len(q) < 12:
            return "none", 0.0
        if q in self.norm:
            return "exact", 1.0
        words = _words(q)
        grams = [tuple(words[i:i + 4]) for i in range(len(words) - 3)]
        if not grams:
            return "none", 0.0
        share = sum(g in self.grams for g in grams) / len(grams)
        return ("close" if share >= 0.85 else "none"), round(share, 2)

    def missing_numbers(self, claim: str) -> list[str]:
        """Numbers in ``claim`` that the paper never states (years and small counts included)."""
        return [n for n in _NUMBER.findall(normalize(claim)) if canonical_number(n) not in self.numbers]


def canonical_number(n: str) -> str:
    """``1,000`` and ``1000`` match; ``0.50`` and ``0.5`` match; ``+3`` and ``3`` match."""
    n = n.lstrip("+")
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", n):
        n = n.replace(",", "")
    n = n.replace(",", ".")
    if "." in n:
        n = n.rstrip("0").rstrip(".")
    return n


def check_item(paper: Paper, item: dict) -> dict:
    """Annotate one ``{"claim", "quote"}`` item with ``support``, ``match`` and ``missing_numbers``."""
    support, share = paper.quote_support(item.get("quote", ""))
    missing = paper.missing_numbers(item.get("claim", ""))
    ok = support != "none" and not missing
    return {**item, "verified": ok, "quote_match": support, "quote_share": share, "missing_numbers": missing}


def status(items: list[dict]) -> str:
    if not items:
        return "empty"
    n = sum(i["verified"] for i in items)
    return "verified" if n == len(items) else "partly verified" if n else "unverified"
