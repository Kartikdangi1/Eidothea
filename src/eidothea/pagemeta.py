"""Paper metadata from any paper page: the tags publishers put there for Google Scholar.

Nearly every publisher, proceedings site, repository and lab page carries Highwire ``citation_*`` meta
tags (``citation_title``, ``citation_author``, ``citation_doi``, ``citation_pdf_url``, ...), often with
Dublin Core (``DC.*``), Open Graph and schema.org JSON-LD next to them. Reading those is the paper
equivalent of reading JSON-LD ``JobPosting`` on a careers page: one adapter for thousands of sites.
The abstract comes from ``citation_abstract``, JSON-LD or an element whose id or class says "abstract".
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser

from eidothea.store import norm_arxiv, norm_doi


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, list[str]] = {}
        self.jsonld: list[str] = []
        self.canonical = ""
        self.title = ""
        self._in_script = False
        self._in_title = False
        self._abstract_depth = 0
        self._abstract: list[str] = []
        self._stack: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("name") or a.get("property") or "").strip().lower()
            if key and a.get("content"):
                self.meta.setdefault(key, []).append(a["content"].strip())
            return
        if tag == "link" and "canonical" in a.get("rel", "").lower() and a.get("href"):
            self.canonical = a["href"]
            return
        if tag in ("br", "img", "hr", "input", "link"):
            return
        self._stack.append(tag)
        if tag == "script" and "ld+json" in a.get("type", "").lower():
            self._in_script = True
            self.jsonld.append("")
        elif tag == "title":
            self._in_title = True
        marker = f"{a.get('id', '')} {a.get('class', '')}".lower()
        if self._abstract_depth:
            self._abstract_depth += 1
        elif re.search(r"\babstract\b", marker) and tag in ("div", "section", "p", "blockquote", "span"):
            self._abstract_depth = 1

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_script = False
        if tag == "title":
            self._in_title = False
        if self._abstract_depth:
            self._abstract_depth -= 1
            if self._abstract_depth == 0:
                self._abstract.append("\n")
        if self._stack and tag in self._stack:
            while self._stack and self._stack.pop() != tag:
                pass

    def handle_data(self, data):
        if self._in_script and self.jsonld:
            self.jsonld[-1] += data
        elif self._in_title:
            self.title += data
        elif self._abstract_depth and not self._in_script:
            self._abstract.append(data)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _jsonld_article(blobs: list[str]) -> dict:
    for blob in blobs:
        try:
            data = json.loads(blob)
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            t = it.get("@type") if isinstance(it, dict) else None
            types = t if isinstance(t, list) else [t]
            if any(x in ("ScholarlyArticle", "Article", "TechArticle", "Report", "Thesis", "Chapter")
                   for x in types):
                return it
    return {}


def parse(html: str, url: str = "") -> dict:
    """A paper record (title, authors, year, date, doi, arxiv, venue, abstract, pdf_url, url); {} if none."""
    p = _MetaParser()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 - malformed pages still yield what was parsed
        pass
    m = p.meta

    def one(*keys: str) -> str:
        for k in keys:
            if m.get(k):
                return _clean(m[k][0])
        return ""

    ld = _jsonld_article(p.jsonld)
    title = one("citation_title", "dc.title", "eprints.title", "prism.title") or _clean(str(ld.get("headline") or
                                                                                              ld.get("name") or ""))
    desc = one("description", "og:description")
    fallback = False
    if not title and one("og:title") and (m.get("author") or re.match(r"(?i)abstract\b", desc)):
        # static paper sites without citation tags (e.g. MICCAI's open-access pages): og:title plus an author
        # tag or an "Abstract ..." description is evidence enough that the page is one paper
        title, fallback = one("og:title"), True
    if not title:
        return {}
    authors = [_clean(a) for a in m.get("citation_author", []) or m.get("dc.creator", [])]
    if not authors and fallback and m.get("author"):
        authors = [_clean(" ".join(reversed(x.split(",", 1))) if x.count(",") == 1 else x)
                   for x in re.split(r"\s+AND\s+|;", m["author"][0]) if _clean(x)]
    if not authors and ld.get("author"):
        al = ld["author"] if isinstance(ld["author"], list) else [ld["author"]]
        authors = [_clean(a.get("name", "") if isinstance(a, dict) else str(a)) for a in al]
    date = one("citation_publication_date", "citation_date", "citation_online_date", "dc.date", "prism.publicationdate",
               "article:published_time") or str(ld.get("datePublished") or "")
    date = date.replace("/", "-")
    year = re.search(r"(19|20)\d{2}", date)
    if fallback and not year:
        year = re.search(r"\byear\s*=\s*\{?((?:19|20)\d{2})", desc)
        year = re.search(r"(19|20)\d{2}", year.group(1)) if year else None
    book = re.search(r"booktitle\s*=\s*\{([^}]+)\}", desc) if fallback else None
    doi = norm_doi(one("citation_doi", "dc.identifier", "prism.doi", "bepress_citation_doi")) or \
        norm_doi(str(ld.get("identifier") or "")) or norm_doi(url)
    arxiv = norm_arxiv(one("citation_arxiv_id")) or norm_arxiv(url) or norm_arxiv(p.canonical)
    abstract = one("citation_abstract", "dc.description", "description", "og:description") or \
        _clean(str(ld.get("abstract") or ld.get("description") or ""))
    if fallback and re.match(r"(?i)abstract\b", abstract):
        rest = re.sub(r"(?i)^abstract[:.]?\s*", "", abstract)
        abstract = re.split(r"\s(?:Links to Paper|Link to the Code|BibTex|Reviews|Review #1|Keywords:)\b", rest)[0]
    if fallback and not doi:
        found = re.search(r"doi\.org/(10\.\d{4,9}/[^\s\\\"<>]+)", desc)
        doi = norm_doi(found.group(1).rstrip(".,;)")) if found else ""
    open_pdf = re.search(r"Open Access Version\)?:?\s*(https?://\S+?\.pdf)", desc) if fallback else None
    on_page = _clean(re.sub(r"(?i)^\s*abstract[:.]?\s*", "", "".join(p._abstract)))
    if len(on_page) > len(abstract):
        abstract = on_page
    return {k: v for k, v in {
        "title": title, "authors": [a for a in authors if a], "date": date[:10] if re.match(r"\d{4}-\d{2}", date) else "",
        "year": int(year.group(0)) if year else None, "doi": doi, "arxiv": arxiv,
        "venue": one("citation_conference_title", "citation_journal_title", "citation_inbook_title",
                     "dc.source", "prism.publicationname") or (_clean(book.group(1)) if book else ""),
        "abstract": abstract, "pdf_url": one("citation_pdf_url", "eprints.document_url") or
        (open_pdf.group(1) if open_pdf else ""),
        "url": p.canonical or url,
    }.items() if v}
