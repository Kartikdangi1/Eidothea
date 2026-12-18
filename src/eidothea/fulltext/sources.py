"""Where full text comes from, tried in order, best and cheapest first.

| source        | papers       | needs                                   | what it gives                         |
|---------------|--------------|-----------------------------------------|---------------------------------------|
| local         | any          | ``--local DIR`` (bulk downloads)        | HTML, JATS, MECA, TEI, LaTeX or PDF   |
| s2orc         | any          | ``--s2orc DIR`` (``fetch-s2orc``)        | S2ORC full text, already in sections  |
| arxiv-html    | arXiv        | nothing                                 | the authors' LaTeX as HTML (best)     |
|               |              |                                         | (all arXiv content from export.arxiv.org, as arXiv asks) |
| arxiv-source  | arXiv        | ``pandoc`` installed                    | LaTeX source through pandoc           |
| pmc           | DOI          | nothing                                 | PubMed Central JATS XML               |
| core          | DOI or title | ``CORE_API_KEY``                        | CORE full text (plain)                |
| unpaywall     | DOI          | ``EIDOTHEA_CONTACT`` with an email, PDF  | open-access PDF of a journal paper    |
| s2-pdf        | any          | a PDF converter                         | Semantic Scholar's open-access PDF    |
| arxiv-pdf     | arXiv        | a PDF converter                         | the arXiv PDF                         |

Every network source goes through ``eidothea.http``, which paces each host on its own, so many papers
can be fetched in parallel while each host still sees the rate it asks for.
"""

from __future__ import annotations

import gzip
import io
import json
import os
import re
import shutil
import urllib.parse
import zipfile
from dataclasses import dataclass
from pathlib import Path

from eidothea import http
from eidothea.fulltext import parsers, pdf
from eidothea.fulltext.document import Document, from_markdown, safe_name

ARXIV_ID = re.compile(r"^(\d{4}\.\d{4,5}|[a-z-]+(\.[A-Z]{2})?/\d{7})(v\d+)?$")


@dataclass
class Paper:
    id: str
    doi: str = ""
    title: str = ""

    @property
    def arxiv(self) -> str:
        return re.sub(r"v\d+$", "", self.id) if ARXIV_ID.match(self.id) else ""

    @property
    def doi_or_id(self) -> str:
        if self.doi:
            return self.doi
        return self.id if self.id.startswith("10.") else ""


class Source:
    name = ""
    needs = ""

    def available(self) -> tuple[bool, str]:
        return True, ""

    def applies(self, paper: Paper) -> bool:
        return True

    def fetch(self, paper: Paper) -> Document | None:
        raise NotImplementedError


def _pdf_ready() -> tuple[bool, str]:
    return (True, "") if pdf.backends() else (False, "no PDF converter (GROBID, Docling or PyMuPDF)")


# ----------------------------------------------------------------------------------------------------- local

def parse_file(paper_id: str, path: Path, *, source: str = "local") -> Document | None:
    """Any full-text file Eidothea understands, recognised by its content."""
    data = path.read_bytes()
    head = data[:4096].lstrip()
    name = path.name.lower()
    if data[:4] == b"%PDF":
        return pdf.parse(paper_id, data, source=source)
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:   # MECA package (bioRxiv/medRxiv bulk): JATS inside
            xmls = [n for n in z.namelist() if n.lower().endswith(".xml") and "manifest" not in n.lower()
                    and "transfer" not in n.lower()]
            for n in sorted(xmls, key=lambda n: -z.getinfo(n).file_size):
                xml = z.read(n)
                if b"<article" in xml[:20000]:
                    return parsers.jats(paper_id, xml, source=source)
        return None
    if head.startswith(b"<") and b"ltx_document" in data[:200000]:
        return parsers.latexml_html(paper_id, data.decode("utf-8", errors="replace"), source=source)
    if head.startswith(b"<") and (b"<TEI" in data[:5000] or b"tei-c.org" in data[:5000]):
        return parsers.tei(paper_id, data, source=source)
    if head.startswith(b"<") and b"<article" in data[:50000]:
        return parsers.jats(paper_id, data, source=source)
    if name.endswith((".md", ".markdown", ".txt")):
        return from_markdown(paper_id, data.decode("utf-8", errors="replace"), source=source, fmt="markdown")
    if data[:2] == b"\x1f\x8b" or name.endswith((".tar", ".tex")):
        return parsers.latex_source(paper_id, data, source=source)
    return None


_EXTENSIONS = (".gz", ".tgz", ".tar", ".pdf", ".html", ".htm", ".xml", ".meca", ".zip", ".md", ".txt", ".tex", ".json")


def file_key(name: str) -> str:
    """``2503.00713v3.pdf`` -> ``2503.00713``; ``10.1101_2024.01.01.123.meca`` -> ``10.1101_2024.01.01.123``."""
    changed = True
    while changed:
        changed = False
        for ext in _EXTENSIONS:
            if name.lower().endswith(ext):
                name, changed = name[: -len(ext)], True
    return re.sub(r"v\d+$", "", name)


class LocalSource(Source):
    name, needs = "local", "--local DIR or EIDOTHEA_LOCAL_FULLTEXT (files named by arXiv id or DOI)"

    def __init__(self, dirs: list[str]) -> None:
        self.dirs = [Path(d) for d in dirs if d]
        self._index: dict[str, list[Path]] | None = None

    def available(self) -> tuple[bool, str]:
        return (True, "") if self.dirs else (False, "no --local directory")

    def index(self) -> dict[str, list[Path]]:
        if self._index is None:
            self._index = {}
            for d in self.dirs:
                for p in d.rglob("*"):
                    if p.is_file():
                        self._index.setdefault(file_key(p.name), []).append(p)
        return self._index

    def fetch(self, paper: Paper) -> Document | None:
        keys = {safe_name(k) for k in (paper.arxiv, paper.id, paper.doi_or_id) if k}
        best = None
        for key in keys:
            for path in self.index().get(key, []):
                doc = parse_file(paper.id, path)
                if doc is not None and doc.usable():
                    return doc
                if doc is not None and (best is None or doc.body_chars > best.body_chars):
                    best = doc
        return best


# ----------------------------------------------------------------------------------------------------- S2ORC

class S2orcSource(Source):
    """Full texts from downloaded S2ORC shards (``fetch-s2orc``), matched by arXiv id or DOI in one pass."""

    name, needs = "s2orc", "--s2orc DIR or EIDOTHEA_S2ORC_DIR (shards from fetch-s2orc, needs S2_API_KEY)"

    def __init__(self, directory: str | None) -> None:
        self.dir = Path(directory) if directory else None
        self.records: dict[str, dict] = {}

    def available(self) -> tuple[bool, str]:
        if not self.dir or not self.dir.is_dir():
            return False, "no S2ORC shards downloaded"
        return True, ""

    def prepare(self, papers: list[Paper]) -> None:
        if not self.available()[0]:
            return
        want: dict[str, str] = {}
        for p in papers:
            if p.arxiv:
                want[f"arxiv:{p.arxiv}"] = p.id
            if p.doi_or_id:
                want[f"doi:{p.doi_or_id.lower()}"] = p.id
        shards = sorted(self.dir.glob("*.gz")) + sorted(self.dir.glob("*.jsonl"))
        print(f"s2orc: scanning {len(shards)} shards for {len(papers)} papers")
        for shard in shards:
            opener = gzip.open if shard.suffix == ".gz" else open
            with opener(shard, "rt") as f:
                for line in f:
                    if '"externalids"' not in line and '"externalIds"' not in line:
                        continue
                    rec = json.loads(line)
                    ext = rec.get("externalids") or rec.get("externalIds") or {}
                    for k in (f"arxiv:{(ext.get('arxiv') or ext.get('ArXiv') or '')}",
                              f"doi:{(ext.get('doi') or ext.get('DOI') or '').lower()}"):
                        if k in want:
                            self.records[want[k]] = rec
        print(f"s2orc: {len(self.records)} of {len(papers)} papers found")

    def fetch(self, paper: Paper) -> Document | None:
        rec = self.records.get(paper.id)
        return parsers.s2orc(paper.id, rec) if rec else None


# ----------------------------------------------------------------------------------------------------- arXiv

class ArxivHtmlSource(Source):
    name, needs = "arxiv-html", "nothing"

    def applies(self, paper: Paper) -> bool:
        return bool(paper.arxiv)

    def fetch(self, paper: Paper) -> Document | None:
        resp = http.get(f"https://export.arxiv.org/html/{paper.arxiv}", attempts=4, quiet=True)
        if not resp.ok or b"ltx_document" not in resp.body:
            return None
        return parsers.latexml_html(paper.id, resp.text())


class ArxivSourceSource(Source):
    name, needs = "arxiv-source", "pandoc on the path"

    def available(self) -> tuple[bool, str]:
        return (True, "") if shutil.which("pandoc") else (False, "pandoc not installed")

    def applies(self, paper: Paper) -> bool:
        return bool(paper.arxiv)

    def fetch(self, paper: Paper) -> Document | None:
        resp = http.get(f"https://export.arxiv.org/src/{paper.arxiv}", attempts=4, quiet=True)
        return parsers.latex_source(paper.id, resp.body) if resp.ok else None


class ArxivPdfSource(Source):
    name, needs = "arxiv-pdf", "a PDF converter"

    def available(self) -> tuple[bool, str]:
        return _pdf_ready()

    def applies(self, paper: Paper) -> bool:
        return bool(paper.arxiv)

    def fetch(self, paper: Paper) -> Document | None:
        resp = http.get(f"https://export.arxiv.org/pdf/{paper.arxiv}", attempts=4, quiet=True)
        return pdf.parse(paper.id, resp.body, source=self.name) if resp.ok and resp.body[:4] == b"%PDF" else None


# ------------------------------------------------------------------------------------------- DOI-based sources

class PmcSource(Source):
    """Europe PMC finds the PubMed Central id of a DOI; PubMed Central's OAI service returns its JATS XML."""

    name, needs = "pmc", "nothing"

    def applies(self, paper: Paper) -> bool:
        return bool(paper.doi_or_id)

    def fetch(self, paper: Paper) -> Document | None:
        q = urllib.parse.quote(f'DOI:"{paper.doi_or_id}"')
        resp = http.get(f"https://www.ebi.ac.uk/europepmc/webservices/rest/search?query={q}&format=json"
                        "&resultType=lite", attempts=3, quiet=True)
        if not resp.ok:
            return None
        hits = json.loads(resp.body).get("resultList", {}).get("result", [])
        pmcid = next((h.get("pmcid") for h in hits if h.get("pmcid")), "")
        if not pmcid:
            return None
        resp = http.get("https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/?verb=GetRecord&metadataPrefix=pmc"
                        f"&identifier=oai:pubmedcentral.nih.gov:{pmcid.removeprefix('PMC')}", attempts=3, quiet=True)
        if not resp.ok or b"<article" not in resp.body:
            return None
        return parsers.jats(paper.id, resp.body, source=self.name)


class CoreSource(Source):
    """CORE (core.ac.uk) aggregates open-access full text from repositories worldwide; needs a free key."""

    name, needs = "core", "CORE_API_KEY (free from core.ac.uk)"

    def available(self) -> tuple[bool, str]:
        return (True, "") if os.environ.get("CORE_API_KEY") else (False, "CORE_API_KEY not set")

    def fetch(self, paper: Paper) -> Document | None:
        if paper.doi_or_id:
            q = f'doi:"{paper.doi_or_id}"'
        elif paper.arxiv:
            q = f'arxivId:"{paper.arxiv}"'
        else:
            return None
        resp = http.get(f"https://api.core.ac.uk/v3/search/works?q={urllib.parse.quote(q)}&limit=1",
                        headers={"Authorization": f"Bearer {os.environ['CORE_API_KEY']}"}, attempts=3, quiet=True)
        if not resp.ok:
            return None
        results = json.loads(resp.body).get("results") or []
        text = (results[0].get("fullText") or "") if results else ""
        if len(text) < 2000:
            return None
        return pdf.from_lines(paper.id, text.splitlines(), source=self.name)


def _pdf_from(url: str, paper: Paper, source: str) -> Document | None:
    url = re.sub(r"^https?://(www\.)?arxiv\.org/", "https://export.arxiv.org/", url)   # arXiv's host for programs
    resp = http.get(url, attempts=3, quiet=True, timeout=180)
    if not resp.ok or resp.body[:4] != b"%PDF":
        return None
    return pdf.parse(paper.id, resp.body, source=source)


class UnpaywallSource(Source):
    """Unpaywall finds legal open-access copies of journal papers; it asks for a contact email."""

    name, needs = "unpaywall", "EIDOTHEA_CONTACT with an email address, and a PDF converter"

    def available(self) -> tuple[bool, str]:
        if "@" not in os.environ.get("EIDOTHEA_CONTACT", ""):
            return False, "EIDOTHEA_CONTACT has no email address"
        return _pdf_ready()

    def applies(self, paper: Paper) -> bool:
        return bool(paper.doi_or_id) and not paper.arxiv

    def fetch(self, paper: Paper) -> Document | None:
        email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", os.environ["EIDOTHEA_CONTACT"]).group(0)
        resp = http.get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(paper.doi_or_id)}?email={email}",
                        attempts=3, quiet=True)
        if not resp.ok:
            return None
        rec = json.loads(resp.body)
        for loc in [rec.get("best_oa_location") or {}, *(rec.get("oa_locations") or [])]:
            if loc.get("url_for_pdf"):
                doc = _pdf_from(loc["url_for_pdf"], paper, self.name)
                if doc is not None:
                    return doc
        return None


class SemanticScholarPdfSource(Source):
    name, needs = "s2-pdf", "a PDF converter (S2_API_KEY makes it faster)"

    def available(self) -> tuple[bool, str]:
        return _pdf_ready()

    def fetch(self, paper: Paper) -> Document | None:
        ref = f"arXiv:{paper.arxiv}" if paper.arxiv else f"DOI:{paper.doi_or_id}" if paper.doi_or_id else ""
        if not ref:
            return None
        headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {}
        resp = http.get(f"https://api.semanticscholar.org/graph/v1/paper/{ref}?fields=openAccessPdf",
                        headers=headers, attempts=3, quiet=True)
        if not resp.ok:
            return None
        url = ((json.loads(resp.body).get("openAccessPdf") or {}).get("url") or "")
        if not url or "arxiv.org" in url:   # arXiv PDFs are arxiv-pdf's job
            return None
        return _pdf_from(url, paper, self.name)


def default_chain(local: list[str], s2orc_dir: str | None) -> list[Source]:
    from eidothea.fulltext.free_versions import ArxivTitleSource, GitHubSource, OpenAlexFreeSource
    return [LocalSource(local), S2orcSource(s2orc_dir), ArxivHtmlSource(), ArxivSourceSource(), PmcSource(),
            ArxivTitleSource(), OpenAlexFreeSource(), CoreSource(), UnpaywallSource(), SemanticScholarPdfSource(),
            GitHubSource(), ArxivPdfSource()]
