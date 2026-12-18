"""PDF to ``Document``, with whichever converter is available, best first.

* **GROBID** (``EIDOTHEA_GROBID_URL``, e.g. ``http://localhost:8070``): a server built for scientific
  papers; returns sections, captions and tables as TEI. ``docker run -p 8070:8070 grobid/grobid:0.8.1``.
* **Docling** (``pip install docling``): layout-aware conversion to Markdown, good on tables.
* **PyMuPDF** (``pip install "eidothea[pdf]"``): plain text with heading detection; fast, rough.

PDFs are only the fallback: arXiv HTML, LaTeX source and JATS XML keep the authors' structure exactly.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import tempfile
from pathlib import Path

from eidothea import config
from eidothea.fulltext.document import Document, Section, clean, from_markdown
from eidothea.fulltext.parsers import tei

_HEADING = re.compile(
    r"^(?:(?:\d+(?:\.\d+){0,3}\.?|[IVX]{1,5}\.?|[A-H]\.?)\s+)?"
    r"(abstract|introduction|background|related work|preliminar\w*|method\w*|approach|model|framework|"
    r"experiments?(?: and results)?|experimental (?:setup|results)|evaluation|results?(?: and discussion)?|"
    r"discussion|analysis|ablations?(?: stud\w+)?|limitations?|conclusions?(?: and future work)?|future work|"
    r"appendix|supplementary material|materials and methods|[A-Z][A-Za-z ,:&()/-]{2,70})$")
_NUMBERED = re.compile(r"^(\d+(?:\.\d+){0,3}\.?|[IVX]{1,5}\.|[A-H]\.)\s+[A-Z]")
_KNOWN = re.compile(r"(?i)^(abstract|introduction|background|related work|methods?|materials and methods|"
                    r"experiments?|results?|discussion|conclusions?|limitations?|references|bibliography|"
                    r"acknowledge?ments?|appendix)$")


def backends() -> list[str]:
    found = []
    if config.has("EIDOTHEA_GROBID_URL"):
        found.append("grobid")
    if importlib.util.find_spec("docling") is not None:
        found.append("docling")
    if importlib.util.find_spec("pymupdf") is not None or importlib.util.find_spec("fitz") is not None:
        found.append("pymupdf")
    return found


def parse(paper_id: str, pdf: bytes, *, source: str) -> Document | None:
    """The first backend that yields a usable document, else the best partial one, else ``None``."""
    best = None
    for name in backends():
        try:
            doc = {"grobid": _grobid, "docling": _docling, "pymupdf": _pymupdf}[name](paper_id, pdf, source)
        except Exception as exc:  # noqa: BLE001 - one backend failing must not stop the others
            print(f"  {paper_id}: {name} failed ({exc.__class__.__name__}: {str(exc)[:80]})")
            continue
        if doc is not None and doc.usable():
            return doc
        if doc is not None and (best is None or doc.body_chars > best.body_chars):
            best = doc
    return best


def _grobid(paper_id: str, pdf: bytes, source: str) -> Document | None:
    url = config.get("EIDOTHEA_GROBID_URL").rstrip("/") + "/api/processFulltextDocument"
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(pdf)
        f.flush()
        p = subprocess.run(["curl", "-sS", "--max-time", "300", "-F", f"input=@{f.name}", "-F",
                            "includeRawCitations=0", "-w", "\n__HTTP__%{http_code}", url],
                           capture_output=True, timeout=320, check=False)
    body, _, code = p.stdout.rpartition(b"\n__HTTP__")
    if code.strip() != b"200":
        return None
    doc = tei(paper_id, body, source=source)
    doc.format = "pdf-grobid"
    return doc


def _docling(paper_id: str, pdf: bytes, source: str) -> Document | None:
    from docling.document_converter import DocumentConverter  # optional dependency

    with tempfile.TemporaryDirectory(prefix="eidothea-pdf-") as tmp:
        path = Path(tmp) / "paper.pdf"
        path.write_bytes(pdf)
        md = DocumentConverter().convert(str(path)).document.export_to_markdown()
    return from_markdown(paper_id, md, source=source, fmt="pdf-docling")


def _pymupdf(paper_id: str, pdf: bytes, source: str) -> Document | None:
    try:
        import pymupdf  # optional dependency (PyMuPDF)
    except ImportError:
        import fitz as pymupdf

    with pymupdf.open(stream=pdf, filetype="pdf") as d:
        lines = [ln for page in d for ln in page.get_text("text").splitlines()]
    return from_lines(paper_id, lines, source=source)


def heading_level(line: str) -> int:
    """``IV. EXPERIMENTS`` 1, ``A. Setup`` 2, ``3.2 Data`` 2, ``3.2.1 Noise`` 3, unnumbered 1."""
    label = line.split(" ")[0]
    if re.fullmatch(r"[A-H]\.", label):
        return 2
    if re.fullmatch(r"\d+(\.\d+)*\.?", label):
        return 1 + label.rstrip(".").count(".")
    return 1


def from_lines(paper_id: str, lines: list[str], *, source: str) -> Document:
    """Lines of PDF text to sections: short lines that look like numbered or well-known headings start one."""
    doc = Document(paper_id, source=source, format="pdf-text")
    doc.notes.append("plain PDF text: headings guessed, tables and equations may be garbled")
    current = Section("", 1)
    doc.sections.append(current)
    para: list[str] = []
    in_abstract = False

    def flush() -> None:
        nonlocal in_abstract
        text = clean(re.sub(r"(\w)-\s+(\w)", r"\1\2", " ".join(para)))   # join hyphenated line breaks
        para.clear()
        if not text:
            return
        if in_abstract:
            doc.abstract = clean(f"{doc.abstract} {text}")
        elif current.title != "__refs__":
            current.paragraphs.append(text)

    for raw in lines:
        line = raw.strip()
        if not doc.title and line and len(line) > 15:
            doc.title = clean(line)
            continue
        is_heading = (len(line) < 80 and not line.endswith((".", ",", ";")) and
                      (_KNOWN.match(re.sub(r"^[\dIVX.]+\s+", "", line)) or _NUMBERED.match(line)) and
                      bool(_HEADING.match(line)))
        if is_heading:
            flush()
            name = re.sub(r"^[\dIVX.]+\s+", "", line)
            in_abstract = name.lower() == "abstract"
            if in_abstract:
                continue
            title = "__refs__" if re.match(r"(?i)(references|bibliography)$", name) else line
            current = Section(title, heading_level(line))
            doc.sections.append(current)
        elif not line:
            flush()
        else:
            para.append(line)
            if line.endswith((".", ":", "?")) and len(line) < 60:
                flush()
    flush()
    doc.sections = [s for s in doc.sections if s.title != "__refs__" and (s.paragraphs or s.title)]
    return doc
