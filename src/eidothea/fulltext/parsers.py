"""Parsers from every full-text format to ``Document``.

* ``latexml_html``  arXiv's HTML versions (LaTeXML), the cleanest source: built from the authors' LaTeX;
* ``jats``          JATS XML: PubMed Central, Europe PMC, bioRxiv/medRxiv bulk (MECA) packages;
* ``tei``           TEI XML from a GROBID server (PDF -> structured text);
* ``s2orc``         a record of the Semantic Scholar S2ORC full-text dataset;
* ``latex_source``  an arXiv e-print (LaTeX) through ``pandoc``, when it is installed.

Equations keep their LaTeX (``$...$``). Reference lists are dropped: a summary must not quote them.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

from eidothea.fulltext.document import Document, Section, clean, from_markdown

# --------------------------------------------------------------------------------------------- LaTeXML HTML

_SKIP_CLASSES = ("ltx_bibliography", "ltx_TOC", "ltx_authors", "ltx_note", "ltx_page_footer", "ltx_dates",
                 "ltx_keywords", "ltx_classification", "ltx_acknowledgements", "ltx_role_footnote")
_SKIP_TAGS = {"nav", "header", "footer", "script", "style", "button", "svg", "annotation", "annotation-xml"}
_VOID = {"img", "br", "hr", "meta", "link", "input", "source", "col", "area", "base", "wbr", "mglyph", "mspace",
         "none", "mprescripts", "malignmark"}
_LEVELS = {"ltx_title_section": 1, "ltx_title_appendix": 1, "ltx_title_subsection": 2,
           "ltx_title_subsubsection": 3, "ltx_title_paragraph": 4, "ltx_title_subparagraph": 4}


class _LatexmlParser(HTMLParser):
    def __init__(self, doc: Document) -> None:
        super().__init__(convert_charrefs=True)
        self.doc = doc
        self.stack: list[tuple[str, str]] = []   # (tag, role)
        self.buf: list[str] = []
        self.row: list[str] = []
        self.rows: list[list[str]] = []
        self.current: Section | None = None
        self.heading_kind = ""

    def _roles(self) -> set[str]:
        return {r for _t, r in self.stack}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        cls = a.get("class") or ""
        roles = self._roles()
        if "skip" in roles:
            if tag not in _VOID:
                self.stack.append((tag, "skip"))
            return
        role = ""
        if tag in _SKIP_TAGS or any(c in cls.split() for c in _SKIP_CLASSES):
            role = "skip"
        elif tag == "math":
            self.buf.append(f" ${a.get('alttext') or ''}$ ")
            role = "skip"
        elif re.fullmatch(r"h[1-6]", tag) and "ltx_title" in cls:
            role, self.buf = "heading", []
            self.heading_kind = next((c for c in cls.split() if c.startswith("ltx_title_")), "")
        elif tag == "div" and "ltx_abstract" in cls.split():
            role = "abstract"
        elif tag == "figcaption":
            role, self.buf = "caption", []
        elif tag == "table" and ("ltx_equation" in cls or "ltx_equationgroup" in cls) and "para" not in roles:
            role, self.buf = "para", []   # a display equation: keep it as its own paragraph
        elif tag == "table" and "ltx_tabular" in cls and "caption" not in roles:
            role, self.rows = "table", []
        elif tag == "tr" and "table" in roles:
            role, self.row = "row", []
        elif tag in ("td", "th") and "row" in roles:
            role, self.buf = "cell", []
        elif tag == "p" and not roles & {"table", "caption", "heading"}:
            role, self.buf = "para", []
        if tag not in _VOID:
            self.stack.append((tag, role))

    def handle_endtag(self, tag: str) -> None:
        if not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, role = self.stack.pop()
            self._close(role)
            if t == tag:
                break

    def _close(self, role: str) -> None:
        text = clean("".join(self.buf)) if role in ("heading", "caption", "cell", "para") else ""
        if role == "heading":
            kind = self.heading_kind
            if kind == "ltx_title_document":
                self.doc.title = text
            elif kind not in ("ltx_title_abstract", "ltx_title_keywords") and text:
                if re.fullmatch(r"(?i)(\d+\s*)?(references|bibliography)", text):
                    self.current = None
                else:
                    self.current = Section(text, _LEVELS.get(kind, 2))
                    self.doc.sections.append(self.current)
        elif role == "caption" and text:
            self.doc.captions.append(text)
        elif role == "cell":
            self.row.append(text)
        elif role == "row" and any(self.row):
            self.rows.append(self.row)
        elif role == "table" and self.rows:
            self.doc.tables.append("\n".join("| " + " | ".join(r) + " |" for r in self.rows))
        elif role == "para" and text:
            if "abstract" in self._roles():
                self.doc.abstract = clean(f"{self.doc.abstract} {text}")
            else:
                if self.current is None:
                    self.current = Section("", 1)
                    self.doc.sections.append(self.current)
                self.current.paragraphs.append(text)
        if role in ("heading", "caption", "cell", "para"):
            self.buf = []

    def handle_data(self, data: str) -> None:
        if "skip" not in self._roles():
            self.buf.append(data)


def latexml_html(paper_id: str, html: str, *, source: str = "arxiv-html") -> Document:
    doc = Document(paper_id, source=source, format="html-latexml")
    start, end = html.find("<article"), html.rfind("</article>")
    if start >= 0 and end > start:
        html = html[start:end + len("</article>")]   # the paper only: no page chrome
    p = _LatexmlParser(doc)
    p.feed(html)
    p.close()
    doc.sections = [s for s in doc.sections if s.paragraphs or s.title]
    return doc


# -------------------------------------------------------------------------------------------------- XML helpers

def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _strip_ns(root: ET.Element) -> ET.Element:
    for el in root.iter():
        el.tag = _local(el.tag)
        el.attrib = {_local(k): v for k, v in el.attrib.items()}
    return root


def _xml_text(el: ET.Element, skip: frozenset[str] = frozenset()) -> str:
    """Text of ``el`` with formulas as LaTeX (``tex-math``) or MathML ``alttext``, and ``skip`` tags left out."""
    out: list[str] = []

    def walk(e: ET.Element) -> None:
        tag = e.tag
        if tag in skip:
            out.append(e.tail or "")
            return
        if tag in ("inline-formula", "disp-formula", "formula"):
            tex = e.find(".//tex-math")
            mml = e.find(".//math")
            if tex is not None and (tex.text or "").strip():
                out.append(f" ${clean(tex.text or '')}$ ")
            elif mml is not None and mml.get("alttext"):
                out.append(f" ${mml.get('alttext')}$ ")
            else:
                out.append(" " + clean("".join(e.itertext())) + " ")
            out.append(e.tail or "")
            return
        if tag == "math":
            out.append(f" ${e.get('alttext') or clean(''.join(e.itertext()))}$ ")
            out.append(e.tail or "")
            return
        out.append(e.text or "")
        for c in e:
            walk(c)
        out.append(e.tail or "")

    out.append(el.text or "")
    for c in el:
        walk(c)
    return clean("".join(out))


def _table_rows(table: ET.Element) -> str:
    rows = []
    for tr in table.iter("tr"):
        cells = [_xml_text(td) for td in tr if td.tag in ("td", "th", "cell")]
        if any(cells):
            rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


# -------------------------------------------------------------------------------------------------------- JATS

def jats(paper_id: str, xml: bytes | str, *, source: str = "jats") -> Document:
    root = _strip_ns(ET.fromstring(xml))
    art = root if root.tag == "article" else root.find(".//article")
    if art is None:
        raise ValueError("no <article> in JATS document")
    doc = Document(paper_id, source=source, format="jats")
    t = art.find("./front/article-meta/title-group/article-title")
    doc.title = _xml_text(t) if t is not None else ""
    ab = art.find("./front/article-meta/abstract")
    if ab is not None:
        doc.abstract = " ".join(_xml_text(p) for p in ab.iter("p")) or _xml_text(ab)
    for fig in art.iter("fig"):
        cap = " ".join(x for x in (_xml_text(fig.find("label")) if fig.find("label") is not None else "",
                                   _xml_text(fig.find("caption")) if fig.find("caption") is not None else "") if x)
        if cap:
            doc.captions.append(cap)
    for tw in art.iter("table-wrap"):
        lab = tw.find("label")
        cap = tw.find("caption")
        text = " ".join(_xml_text(x) for x in (lab, cap) if x is not None)
        if text:
            doc.captions.append(text)
        tab = tw.find(".//table")
        if tab is not None:
            rows = _table_rows(tab)
            if rows:
                doc.tables.append(rows)

    def sections(parent: ET.Element, level: int) -> None:
        for sec in parent.findall("sec"):
            title = sec.find("title")
            s = Section(_xml_text(title) if title is not None else "", level)
            for child in sec:
                if child.tag == "p":
                    text = _xml_text(child, frozenset({"fig", "table-wrap"}))
                    if text:
                        s.paragraphs.append(text)
                elif child.tag == "list":
                    s.paragraphs += [x for x in (_xml_text(li) for li in child.iter("list-item")) if x]
                elif child.tag == "disp-formula":
                    s.paragraphs.append(_xml_text(child))
            doc.sections.append(s)
            sections(sec, level + 1)

    body = art.find("./body")
    if body is not None:
        loose = [x for x in (_xml_text(p, frozenset({"fig", "table-wrap"})) for p in body.findall("p")) if x]
        if loose:
            doc.sections.append(Section("", 1, loose))
        sections(body, 1)
    back = art.find("./back")
    if back is not None:
        for app in back.iter("app"):
            sections(_wrap(app), 1)
    return doc


def _wrap(app: ET.Element) -> ET.Element:
    """An appendix as a parent of one <sec>, so the section walker reads it like the body."""
    holder = ET.Element("holder")
    sec = ET.SubElement(holder, "sec")
    sec.extend(list(app))
    return holder


# --------------------------------------------------------------------------------------------- TEI (GROBID)

def tei(paper_id: str, xml: bytes | str, *, source: str = "grobid") -> Document:
    root = _strip_ns(ET.fromstring(xml))
    doc = Document(paper_id, source=source, format="tei")
    t = root.find(".//teiHeader//titleStmt/title")
    doc.title = _xml_text(t) if t is not None else ""
    ab = root.find(".//profileDesc/abstract")
    if ab is not None:
        doc.abstract = " ".join(_xml_text(p) for p in ab.iter("p"))
    for fig in root.iter("figure"):
        head, desc = fig.find("head"), fig.find("figDesc")
        cap = " ".join(_xml_text(x) for x in (head, desc) if x is not None)
        if cap:
            doc.captions.append(cap)
        table = fig.find("table")
        if table is not None:
            rows = []
            for row in table.iter("row"):
                cells = [_xml_text(c) for c in row.iter("cell")]
                if any(cells):
                    rows.append("| " + " | ".join(cells) + " |")
            if rows:
                doc.tables.append("\n".join(rows))
    body = root.find(".//text/body")
    for div in body.iter("div") if body is not None else []:
        head = div.find("head")
        s = Section(_xml_text(head) if head is not None else "", 1 + ("." in (head.get("n") or "") if head is not None
                                                                     else 0))
        s.paragraphs = [x for x in (_xml_text(p, frozenset({"figure"})) for p in div.findall("p")) if x]
        s.paragraphs += [_xml_text(f) for f in div.findall("formula")]
        if s.paragraphs or s.title:
            doc.sections.append(s)
    return doc


# ------------------------------------------------------------------------------------------------------ S2ORC

def _spans(annotations: dict, key: str) -> list[dict]:
    value = annotations.get(key)
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return []
    return sorted(value or [], key=lambda s: int(s.get("start", 0)))


def s2orc(paper_id: str, record: dict, *, source: str = "s2orc") -> Document:
    """A record of the S2ORC dataset: ``content.text`` plus character-span annotations."""
    content = record.get("content") or {}
    text = content.get("text") or ""
    ann = content.get("annotations") or {}
    doc = Document(paper_id, source=source, format="s2orc")

    def span_text(s: dict) -> str:
        return clean(text[int(s["start"]):int(s["end"])])

    titles = _spans(ann, "title")
    doc.title = span_text(titles[0]) if titles else record.get("title", "")
    doc.abstract = " ".join(span_text(s) for s in _spans(ann, "abstract"))
    doc.captions = [span_text(s) for s in _spans(ann, "figurecaption")]
    headers = _spans(ann, "sectionheader")
    paras = _spans(ann, "paragraph")
    if not paras:
        body = [clean(p) for p in re.split(r"\n\s*\n", text) if clean(p)]
        doc.sections = [Section("", 1, body)]
        doc.notes.append("no paragraph annotations: split on blank lines")
        return doc
    current = Section("", 1)
    doc.sections.append(current)
    h = 0
    for p in paras:
        while h < len(headers) and int(headers[h]["start"]) <= int(p["start"]):
            title = span_text(headers[h])
            number = ((headers[h].get("attributes") or {}).get("n") or "")
            if re.fullmatch(r"(?i)(references|bibliography)", title):
                current = Section("__refs__", 1)
            else:
                current = Section(f"{number} {title}".strip(), 1 + number.count("."))
                doc.sections.append(current)
            h += 1
        if current.title != "__refs__":
            current.paragraphs.append(span_text(p))
    doc.sections = [s for s in doc.sections if s.paragraphs]
    return doc


# ---------------------------------------------------------------------------------------------- LaTeX source

def _safe_extract(tar: tarfile.TarFile, dest: Path) -> None:
    """Extract regular files only, never outside ``dest`` (archives are untrusted)."""
    root = dest.resolve()
    for m in tar.getmembers():
        target = (dest / m.name).resolve()
        if not m.isfile() or not str(target).startswith(str(root) + "/") or m.size > 50_000_000:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        f = tar.extractfile(m)
        if f is not None:
            target.write_bytes(f.read())


def _latex_plain(snippet: str, cwd: Path) -> str:
    """A LaTeX fragment (title, abstract) as plain text, through pandoc."""
    try:
        out = subprocess.run(["pandoc", "-f", "latex", "-t", "plain", "--wrap=none"], input=snippet.encode(),
                             cwd=cwd, capture_output=True, timeout=60, check=False)
    except subprocess.TimeoutExpired:
        return ""
    return clean(out.stdout.decode("utf-8", errors="replace"))


def latex_source(paper_id: str, eprint: bytes, *, source: str = "arxiv-source") -> Document | None:
    """An arXiv e-print (tar.gz, or one gzipped .tex) to ``Document`` through pandoc; ``None`` without pandoc."""
    if not shutil.which("pandoc"):
        return None
    with tempfile.TemporaryDirectory(prefix="eidothea-src-") as tmp:
        d = Path(tmp)
        try:
            with tarfile.open(fileobj=io.BytesIO(eprint), mode="r:*") as tar:
                _safe_extract(tar, d)
        except tarfile.TarError:
            try:
                (d / "main.tex").write_bytes(gzip.decompress(eprint))
            except OSError:
                (d / "main.tex").write_bytes(eprint)
        mains = [p for p in d.rglob("*.tex")
                 if re.search(rb"\\begin\{document\}", p.read_bytes()[:2_000_000])]
        if not mains:
            return None
        main = max(mains, key=lambda p: p.stat().st_size)
        try:
            out = subprocess.run(["pandoc", main.name, "-f", "latex", "-t", "markdown-raw_attribute", "--wrap=none"],
                                 cwd=main.parent, capture_output=True, timeout=180, check=False)
        except subprocess.TimeoutExpired:
            return None
        md = out.stdout.decode("utf-8", errors="replace")
        if not md.strip():
            return None
        doc = from_markdown(paper_id, md, source=source, fmt="latex", title_heading=False)
        tex = main.read_text(errors="replace")
        title = re.search(r"\\title(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", tex)
        abstract = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S)
        doc.title = _latex_plain(title.group(1), main.parent) if title else ""
        doc.abstract = _latex_plain(abstract.group(1), main.parent) if abstract else ""
        doc.notes.append("converted from LaTeX by pandoc; custom macros may be lost")
        return doc
