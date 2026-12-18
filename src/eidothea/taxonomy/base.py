"""What every taxonomy shares: compiled regex tagging over title + abstract.

A taxonomy module lists ``SUBFIELDS`` as ``(id, group, label, regex)`` rows (lowercase ASCII regexes)
and gets its ``tag`` and ``tag_title`` from ``tagger``::

    SUBFIELDS = [("grasp", "manipulation", "Grasping", r"grasp")]
    tag, tag_title = tagger(SUBFIELDS)
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence

Row = tuple[str, str, str, str]


def tagger(subfields: Sequence[Row]) -> tuple[Callable[[str, str], list[str]], Callable[[str], set[str]]]:
    """``tag(title, abstract)`` (subfield ids in table order) and ``tag_title(title)`` for a table."""
    compiled = [(i, re.compile(rx)) for i, _g, _l, rx in subfields]

    def tag(title: str, abstract: str) -> list[str]:
        text = f"{title} {abstract}".lower()
        return [i for i, rx in compiled if rx.search(text)]

    def tag_title(title: str) -> set[str]:
        """Subfields whose regex matches the title alone (a stronger signal than the abstract)."""
        low = title.lower()
        return {i for i, rx in compiled if rx.search(low)}

    return tag, tag_title


def groups(subfields: Sequence[Row]) -> dict[str, tuple[str, ...]]:
    """Subfield ids per group, in table order."""
    out: dict[str, tuple[str, ...]] = {}
    for i, g, _l, _rx in subfields:
        out[g] = (*out.get(g, ()), i)
    return out
