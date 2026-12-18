"""The one shape every full text is turned into, whatever format or source it came from."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Below this, a "full text" is probably an abstract page, an error page or a failed parse.
MIN_CHARS = 3000


@dataclass
class Section:
    title: str
    level: int = 1
    paragraphs: list[str] = field(default_factory=list)


@dataclass
class Document:
    id: str
    title: str = ""
    abstract: str = ""
    sections: list[Section] = field(default_factory=list)
    captions: list[str] = field(default_factory=list)   # figure and table captions, as printed
    tables: list[str] = field(default_factory=list)     # tables as pipe-separated rows
    source: str = ""                                   # which source produced it
    format: str = ""                                   # html-latexml, jats, tei, s2orc, pdf-text, latex, markdown
    notes: list[str] = field(default_factory=list)

    @property
    def body_chars(self) -> int:
        return sum(len(p) for s in self.sections for p in s.paragraphs)

    def usable(self) -> bool:
        """Enough body text, in more than one section, to be a full paper rather than an abstract."""
        return self.body_chars >= MIN_CHARS and sum(1 for s in self.sections if s.paragraphs) >= 2

    def text(self) -> str:
        """Plain text of everything a summary may quote: title, abstract, sections, captions, tables."""
        parts = [self.title, self.abstract]
        for s in self.sections:
            parts.append(s.title)
            parts.extend(s.paragraphs)
        parts.extend(self.captions)
        parts.extend(self.tables)
        return "\n\n".join(p for p in parts if p)

    def to_markdown(self) -> str:
        out = [f"# {self.title or self.id}", ""]
        if self.abstract:
            out += ["## Abstract", "", self.abstract, ""]
        for s in self.sections:
            out += ["#" * min(s.level + 1, 6) + " " + (s.title or "(untitled)"), ""]
            for p in s.paragraphs:
                out += [p, ""]
        if self.captions:
            out += ["## Figure and table captions", ""] + [f"- {c}" for c in self.captions] + [""]
        if self.tables:
            out += ["## Tables", ""] + [t + "\n" for t in self.tables]
        return "\n".join(out).rstrip() + "\n"

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        path_for(directory, self.id, ".md").write_text(self.to_markdown())
        out = path_for(directory, self.id, ".json")
        out.write_text(json.dumps(asdict(self), ensure_ascii=False))
        return out

    @classmethod
    def load(cls, path: Path) -> Document:
        d = json.loads(Path(path).read_text())
        d["sections"] = [Section(**s) for s in d.get("sections", [])]
        return cls(**d)


def safe_name(paper_id: str) -> str:
    """A file name for an arXiv id or DOI: ``10.1101/2024.01.01.123`` -> ``10.1101_2024.01.01.123``."""
    return re.sub(r"[^A-Za-z0-9._-]+", "_", paper_id).strip("_")


def path_for(directory: Path, paper_id: str, ext: str) -> Path:
    """``<directory>/<safe id><ext>``. Not ``with_suffix``: arXiv ids contain a dot (``2503.00713``)."""
    return Path(directory) / f"{safe_name(paper_id)}{ext}"


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def from_markdown(paper_id: str, md: str, *, source: str, fmt: str, title_heading: bool = True) -> Document:
    """Split Markdown (from pandoc, Docling, Marker, ...) into sections at its headings.

    With ``title_heading`` the first ``#`` heading is the paper's title and ``##`` the top section level
    (Docling, Marker); without it every heading is a section and ``#`` is the top level (pandoc).
    """
    doc = Document(paper_id, source=source, format=fmt)
    current: Section | None = None
    para: list[str] = []

    def flush() -> None:
        if para and current is not None:
            text = clean(" ".join(para))
            if text:
                current.paragraphs.append(text)
        para.clear()

    for line in md.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if m:
            flush()
            title, level = clean(re.sub(r"\{[^}]*\}$", "", m.group(2))), len(m.group(1))
            if title_heading and not doc.title and level == 1 and not doc.sections:
                doc.title = title
                continue
            if re.fullmatch(r"(?i)abstract", title):
                current = Section("Abstract", level)
                doc.sections.append(current)
                continue
            if re.fullmatch(r"(?i)(references|bibliography|acknowledge?ments?)", title):
                current = None
                continue
            current = Section(title, max(level - 1, 1) if title_heading else level)
            doc.sections.append(current)
        elif not line.strip():
            flush()
        elif current is not None:
            para.append(line.strip())
        elif line.strip() and not doc.sections:
            current = Section("", 1)
            doc.sections.append(current)
            para.append(line.strip())
    flush()
    if doc.sections and doc.sections[0].title == "Abstract":
        doc.abstract = " ".join(doc.sections.pop(0).paragraphs)
    return doc
