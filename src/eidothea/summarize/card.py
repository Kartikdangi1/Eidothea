"""The evidence card: a paper's key sentences, copied verbatim and labelled with their section.

No model, no network, a few milliseconds a paper. Because every line is quoted, nothing can be
invented; the price is that nothing is explained either. Sections are recognised by their titles.
"""

from __future__ import annotations

import re

from eidothea.fulltext.document import Document

KINDS = {
    "intro": r"introduction|overview|motivation",
    "method": r"method|approach|model|framework|architecture|algorithm|preliminar|formulation|design|"
              r"materials and methods|our (system|model)",
    "results": r"experiment|result|evaluation|benchmark|ablation|analysis|comparison|performance",
    "limits": r"limitation|discussion|future work|broader impact|threats to validity",
    "conclusion": r"conclusion|summary|concluding",
}
CONTRIBUTION = re.compile(r"\b(we|our|this (paper|work|study))\b.{0,80}?\b(propos|present|introduc|develop|show|"
                          r"demonstrat|contribut|achiev|outperform|establish|find|found)\w*", re.I)
RESULT = re.compile(r"\d+(?:\.\d+)?\s?(%|x\b|×|times|fold|points?|pp\b|db\b|ms\b|hz\b)|±|"
                    r"\b(outperform|improv|reduc|increas|faster|slower|higher|lower|better|worse|surpass)\w*.{0,80}\d",
                    re.I)
LIMIT = re.compile(r"\b(limitation|limited to|does not|do not|cannot|can not|fail(s|ed)?|future work|remains? "
                   r"(open|unclear|challenging)|only (works|applies|tested)|we (leave|did not))\b", re.I)
_ABBREV = re.compile(r"\b(e\.g|i\.e|et al|fig|figs|eq|eqs|sec|tab|vs|approx|resp|cf|no|ref|refs)\.$", re.I)


def sentences(paragraph: str) -> list[str]:
    parts, buf = [], ""
    for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z(\[$])", paragraph):
        buf = f"{buf} {piece}".strip() if buf else piece
        if not _ABBREV.search(buf) and not re.search(r"\d\.$", buf):
            parts.append(buf)
            buf = ""
    if buf:
        parts.append(buf)
    return [s for s in parts if 25 <= len(s) <= 600]


def kind_of(title: str) -> str:
    t = title.lower()
    return next((k for k, rx in KINDS.items() if re.search(rx, t)), "")


def card(doc: Document, *, per_kind: int = 8) -> dict:
    """``{"contributions": [...], "method": [...], "results": [...], "limitations": [...], "captions": [...]}``.

    Each item is ``{"quote", "section"}``; quotes are the paper's own sentences.
    """
    out: dict[str, list[dict]] = {"contributions": [], "method": [], "results": [], "limitations": [], "captions": []}
    seen: set[str] = set()

    def add(key: str, text: str, section: str) -> None:
        if text not in seen and len(out[key]) < per_kind:
            seen.add(text)
            out[key].append({"quote": text, "section": section})

    for s in sentences(doc.abstract):
        if CONTRIBUTION.search(s):
            add("contributions", s, "Abstract")
        elif RESULT.search(s):
            add("results", s, "Abstract")
    parent = ""
    for sec in doc.sections:
        if sec.level == 1:
            parent = sec.title
        kind = kind_of(sec.title) or kind_of(parent)
        sents = [s for p in sec.paragraphs for s in sentences(p)]
        if kind == "intro":
            for s in sents:
                if CONTRIBUTION.search(s):
                    add("contributions", s, sec.title)
        elif kind == "method":
            for s in sents[:2]:
                add("method", s, sec.title)
        if kind in ("results", "conclusion", "limits"):
            for s in sents:
                if RESULT.search(s):
                    add("results", s, sec.title)
        for s in sents:
            if LIMIT.search(s) and (kind in ("limits", "conclusion", "results") or "limitation" in s.lower()):
                add("limitations", s, sec.title)
    for c in doc.captions[:per_kind]:
        add("captions", c, "caption")
    return out


LABELS = {"contributions": "What the authors say they contribute", "method": "How it works",
          "results": "Results with numbers", "limitations": "Limitations and open points",
          "captions": "Figures and tables"}


def to_markdown(doc: Document, c: dict) -> str:
    lines = [f"## Evidence card: {doc.title or doc.id}", "",
             f"Quoted verbatim from the full text ({doc.source}, {doc.format}); nothing here is paraphrased.", ""]
    for key, label in LABELS.items():
        if c.get(key):
            lines += [f"**{label}**", ""]
            lines += [f"- {i['quote']} *({i['section'] or 'untitled section'})*" for i in c[key]]
            lines.append("")
    return "\n".join(lines)
