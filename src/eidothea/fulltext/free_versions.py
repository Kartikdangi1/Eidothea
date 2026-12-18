"""Legal free versions of paywalled papers: preprints, repository copies, author and conference copies.

    eidothea find-free 10.1007/978-3-319-24574-4_28 10.1145/3065386      # where can these be read for free?
    eidothea fetch-fulltext --ids 10.1145/3065386                       # the chain tries these routes too

Most journal and conference papers have a version their authors or publishers made free:

* ``openalex-oa``  every location OpenAlex marks open access: free-to-read publisher PDFs, repository and
                   institutional copies, the conference version of a journal paper;
* ``arxiv-title``  the arXiv preprint, found by exact title (title similarity and year checked);
* ``github``       the authors' repository or project page: README links to an arXiv preprint or a PDF
                   on the repository's own GitHub Pages site (``GITHUB_TOKEN`` raises the search limit);
* ``unpaywall`` and ``s2-pdf`` in ``eidothea.fulltext.sources`` add Unpaywall's and Semantic Scholar's
  open-access links (author and lab pages among them).

Every PDF found this way must show the paper's title in its first page before it is accepted, so a
wrong file is never stored as the paper. Shadow libraries (Sci-Hub, LibGen, Anna's Archive) and
request forums are not used: they distribute copyrighted copies without permission.
"""

from __future__ import annotations

import argparse
import base64
import difflib
import json
import os
import re
import sys
import urllib.parse

from eidothea import arxiv, http, pagemeta
from eidothea.fulltext import pdf
from eidothea.fulltext.document import Document
from eidothea.fulltext.sources import (ArxivHtmlSource, ArxivPdfSource, ArxivSourceSource, Paper, Source,
                                       _pdf_ready)
from eidothea.store import norm_arxiv, normalize_title

RETIRED_HOSTS = ("citeseerx.ist.psu.edu",)        # CiteSeerX now redirects to the Internet Archive


def title_similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalize_title(a), normalize_title(b)).ratio()


def shows_title(doc: Document, title: str) -> bool:
    """Does the parsed document carry ``title`` (its own title field, or its first 1,500 characters)?"""
    if not title:
        return True
    want = normalize_title(title)
    if doc.title and title_similarity(doc.title, title) >= 0.85:
        return True
    head = normalize_title(doc.text()[:1500])
    words = want.split()
    return len(words) >= 3 and " ".join(words[: min(8, len(words))]) in head


def _arxiv_doc(arxiv_id: str, paper: Paper) -> Document | None:
    """Full text of the arXiv version, through the same sources a paper with an arXiv id uses."""
    alias = Paper(arxiv_id, paper.doi, paper.title)
    for src in (ArxivHtmlSource(), ArxivSourceSource(), ArxivPdfSource()):
        if src.available()[0]:
            doc = src.fetch(alias)
            if doc is not None and doc.usable():
                doc.id = paper.id
                doc.notes.append(f"free version: arXiv {arxiv_id}")
                return doc
    return None


def _pdf_doc(url: str, paper: Paper, source: str) -> Document | None:
    url = re.sub(r"^https?://(www\.)?arxiv\.org/", "https://export.arxiv.org/", url)
    resp = http.get(url, attempts=3, quiet=True, timeout=180)
    if not resp.ok:
        return None
    if resp.body[:4] != b"%PDF":
        meta = pagemeta.parse(resp.text(), url)          # a landing page: follow its citation_pdf_url
        if meta.get("arxiv"):
            return _arxiv_doc(meta["arxiv"], paper)
        if not meta.get("pdf_url") or meta["pdf_url"] == url:
            return None
        resp = http.get(meta["pdf_url"], attempts=3, quiet=True, timeout=180)
        if not resp.ok or resp.body[:4] != b"%PDF":
            return None
    doc = pdf.parse(paper.id, resp.body, source=source)
    if doc is None or not shows_title(doc, paper.title):
        return None
    doc.notes.append(f"free version: {url}")
    return doc


# ------------------------------------------------------------------------------------------------- OpenAlex

def openalex_locations(doi: str) -> dict:
    """OpenAlex's record of a DOI: title, year and every location with its open-access flags."""
    from eidothea.discover.sources import openalex_params
    params = {k: v for k, v in openalex_params().items() if k != "select"}
    params["select"] = "id,title,publication_year,open_access,locations,best_oa_location,ids"
    resp = http.get(f"https://api.openalex.org/works/doi:{urllib.parse.quote(doi)}?"
                    f"{urllib.parse.urlencode(params)}", attempts=3, quiet=True)
    return json.loads(resp.body) if resp.ok else {}


def sibling_works(title: str, own_id: str = "") -> list[dict]:
    """Other OpenAlex records of the same work (same title): a journal paper's conference version, a
    preprint, a repository copy. OpenAlex keeps them apart more often than one would expect."""
    from eidothea.discover.sources import openalex_params
    params = {k: v for k, v in openalex_params().items() if k != "select"}
    q = re.sub(r"[^\w\s-]", " ", title).strip()
    params.update({"filter": f"title.search:{q}", "per-page": 10,
                   "select": "id,title,publication_year,open_access,locations,best_oa_location,ids"})
    resp = http.get(f"https://api.openalex.org/works?{urllib.parse.urlencode(params)}", attempts=3, quiet=True)
    if not resp.ok:
        return []
    return [w for w in json.loads(resp.body).get("results") or []
            if w.get("id") != own_id and title_similarity(w.get("title") or "", title) >= 0.95]


def all_free_locations(work: dict) -> list[dict]:
    """Free locations of a work and of its sibling records, best first, without duplicates."""
    locs = free_locations(work)
    for sib in sibling_works(work.get("title") or "", work.get("id", "")) if work.get("title") else []:
        for loc in free_locations(sib):
            if all(x.get("url") != loc.get("url") or (loc.get("arxiv") and x.get("arxiv") != loc["arxiv"])
                   for x in locs):
                loc["where"] = f"{loc['where']} (same paper, other record)"
                locs.append(loc)
    locs.sort(key=lambda x: (0 if x.get("arxiv") else 1 if x.get("pdf") else 2))
    return locs


def free_locations(work: dict) -> list[dict]:
    """Open-access locations worth trying, best first: arXiv, PDFs, then landing pages."""
    out = []
    ids = work.get("ids") or {}
    if norm_arxiv(ids.get("arxiv") or ""):
        out.append({"kind": "preprint", "arxiv": norm_arxiv(ids["arxiv"]), "where": "arXiv"})
    for loc in [work.get("best_oa_location") or {}, *(work.get("locations") or [])]:
        if not loc or not loc.get("is_oa"):
            continue
        url = loc.get("pdf_url") or loc.get("landing_page_url") or ""
        if not url or any(h in url for h in RETIRED_HOSTS):
            continue
        src = (loc.get("source") or {})
        a = norm_arxiv(url)
        item = {"kind": "preprint" if a else ("repository" if src.get("type") == "repository" else
                                                 "publisher (free to read)"),
                "where": src.get("display_name") or urllib.parse.urlsplit(url).hostname or "",
                "url": url, "pdf": bool(loc.get("pdf_url")), "version": loc.get("version") or "",
                "license": loc.get("license") or ""}
        if a:
            item["arxiv"] = a
        if all(x.get("url") != url and (not a or x.get("arxiv") != a) for x in out):
            out.append(item)
    out.sort(key=lambda x: (0 if x.get("arxiv") else 1 if x.get("pdf") else 2))
    return out


class OpenAlexFreeSource(Source):
    name, needs = "openalex-oa", "a PDF converter for PDFs (arXiv copies need none)"

    def applies(self, paper: Paper) -> bool:
        return bool(paper.doi_or_id) and not paper.arxiv

    def fetch(self, paper: Paper) -> Document | None:
        work = openalex_locations(paper.doi_or_id)
        if not work:
            return None
        paper.title = paper.title or work.get("title") or ""
        for loc in all_free_locations(work):
            if loc.get("arxiv"):
                doc = _arxiv_doc(loc["arxiv"], paper)
            elif _pdf_ready()[0]:
                doc = _pdf_doc(loc["url"], paper, self.name)
            else:
                doc = None
            if doc is not None:
                return doc
        return None


# ---------------------------------------------------------------------------------------------- arXiv title

def arxiv_by_title(title: str, year: int | None = None) -> str:
    """The arXiv id of a preprint with this title (similarity >= 0.92, not posted years after), or ''."""
    words = re.findall(r"[A-Za-z0-9]+", title)[:14]
    if len(words) < 3:
        return ""
    rows, _total = arxiv.search(f'ti:"{" ".join(words)}"', max_results=5)
    best, best_score = "", 0.92
    for r in rows:
        score = title_similarity(r["title"], title)
        posted = int(r["created"][:4]) if r.get("created") else 0
        if score >= best_score and (not year or not posted or posted <= year + 2):
            best, best_score = r["id"], score
    return best


class ArxivTitleSource(Source):
    name, needs = "arxiv-title", "nothing"

    def applies(self, paper: Paper) -> bool:
        return not paper.arxiv

    def fetch(self, paper: Paper) -> Document | None:
        if not paper.title and paper.doi_or_id:
            paper.title = (openalex_locations(paper.doi_or_id) or {}).get("title") or ""
        a = arxiv_by_title(paper.title) if paper.title else ""
        return _arxiv_doc(a, paper) if a else None


# ---------------------------------------------------------------------------------------------------- GitHub

PAPER_HOSTS = ("arxiv.org", "openreview.net", "aclanthology.org", "openaccess.thecvf.com", "proceedings.mlr.press",
               "papers.nips.cc", "proceedings.neurips.cc", "roboticsproceedings.org", "jmlr.org")


def readme_links(readme: str, owner: str, repo: str) -> list[dict]:
    """Paper links an author's README gives: arXiv ids, and PDFs on known paper hosts or the repo's own pages."""
    out = []
    for m in re.finditer(r"https?://[^\s)\]>\"'<]+", readme):
        url = m.group(0).rstrip(".,;")
        host = (urllib.parse.urlsplit(url).hostname or "").lower()
        a = norm_arxiv(url)
        if a:
            out.append({"arxiv": a, "url": url})
        elif url.lower().endswith(".pdf") and (any(host.endswith(h) for h in PAPER_HOSTS)
                                               or host == f"{owner.lower()}.github.io"
                                               or url.startswith(f"https://github.com/{owner}/{repo}/")
                                               or url.startswith(f"https://raw.githubusercontent.com/{owner}/{repo}/")):
            out.append({"url": url})
    seen, uniq = set(), []
    for x in out:
        key = x.get("arxiv") or x["url"]
        if key not in seen:
            seen.add(key)
            uniq.append(x)
    return uniq


def github_candidates(title: str, limit: int = 3) -> list[dict]:
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    q = urllib.parse.quote(f'"{title}" in:readme')
    resp = http.get(f"https://api.github.com/search/repositories?q={q}&per_page={limit}", headers=headers,
                    attempts=2, quiet=True)
    if not resp.ok:
        return []
    out = []
    for item in (json.loads(resp.body).get("items") or [])[:limit]:
        owner, repo = item["full_name"].split("/", 1)
        r = http.get(f"https://api.github.com/repos/{owner}/{repo}/readme", headers=headers, attempts=2, quiet=True)
        if not r.ok:
            continue
        body = json.loads(r.body)
        text = base64.b64decode(body.get("content") or b"").decode("utf-8", errors="replace")
        for link in readme_links(text, owner, repo):
            out.append({**link, "repo": item["full_name"]})
    return out


class GitHubSource(Source):
    name, needs = "github", "nothing (GITHUB_TOKEN raises GitHub's search limit)"

    def applies(self, paper: Paper) -> bool:
        return not paper.arxiv

    def fetch(self, paper: Paper) -> Document | None:
        if not paper.title:
            return None
        for c in github_candidates(paper.title):
            if c.get("arxiv"):
                doc = _arxiv_doc(c["arxiv"], paper)
            elif _pdf_ready()[0]:
                doc = _pdf_doc(c["url"], paper, self.name)
            else:
                doc = None
            if doc is not None:
                doc.notes.append(f"via the authors' repository {c['repo']}")
                return doc
        return None


# ------------------------------------------------------------------------------------------------- find-free

def find_free(item: str, *, github: bool = True) -> dict:
    """Every legal free version found for one DOI or arXiv id, without downloading anything."""
    a = norm_arxiv(item)
    if a:
        return {"id": item, "versions": [{"kind": "preprint", "where": "arXiv", "arxiv": a}]}
    work = openalex_locations(item.strip())
    title = work.get("title") or ""
    versions = all_free_locations(work) if work else []
    if title and not any(v.get("arxiv") for v in versions):
        found = arxiv_by_title(title, work.get("publication_year"))
        if found:
            versions.insert(0, {"kind": "preprint", "where": "arXiv (title match)", "arxiv": found})
    headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {}
    resp = http.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{urllib.parse.quote(item.strip())}"
                    "?fields=openAccessPdf", headers=headers, attempts=3 if headers else 2, quiet=True)
    url = ((json.loads(resp.body).get("openAccessPdf") or {}).get("url") or "") if resp.ok else ""
    if url and all(v.get("url") != url for v in versions):
        versions.append({"kind": "open-access PDF (Semantic Scholar)", "where":
                         urllib.parse.urlsplit(url).hostname or "", "url": url})
    elif not resp.ok:
        versions_note = "Semantic Scholar rate-limited: set S2_API_KEY"
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", os.environ.get("EIDOTHEA_CONTACT", ""))
    if email:
        r = http.get(f"https://api.unpaywall.org/v2/{urllib.parse.quote(item.strip())}?email={email.group(0)}",
                     attempts=2, quiet=True)
        for loc in (json.loads(r.body).get("oa_locations") or []) if r.ok else []:
            u = loc.get("url_for_pdf") or loc.get("url")
            if u and all(v.get("url") != u for v in versions) and not any(h in u for h in RETIRED_HOSTS):
                versions.append({"kind": f"{loc.get('host_type', 'open')} copy (Unpaywall)",
                                 "where": urllib.parse.urlsplit(u).hostname or "", "url": u})
    if github and title:
        for c in github_candidates(title):
            versions.append({"kind": "author repository", "where": c["repo"], **{k: c[k] for k in ("arxiv", "url")
                                                                                  if k in c}})
    out = {"id": item, "title": title, "open_access": (work.get("open_access") or {}).get("oa_status", ""),
           "versions": versions}
    if "versions_note" in locals():
        out["note"] = versions_note
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea find-free", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="+", help="DOIs (or arXiv ids)")
    ap.add_argument("--no-github", action="store_true", help="skip the GitHub search")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    results = [find_free(i, github=not args.no_github) for i in args.ids]
    if args.json:
        print(json.dumps(results, indent=1))
        return 0
    for r in results:
        print(f"{r['id']}  {r.get('title', '')[:80]}  [{r.get('open_access') or 'n/a'}]")
        if r.get("note"):
            print(f"    ({r['note']})")
        if not r["versions"]:
            print("    no free version found (try with S2_API_KEY / EIDOTHEA_CONTACT set: fetch-fulltext also asks "
                  "Semantic Scholar and Unpaywall)")
        for v in r["versions"]:
            where = f"arXiv:{v['arxiv']}" if v.get("arxiv") else v.get("url", "")
            print(f"    {v['kind']:<26} {v.get('where', '')[:40]:<40} {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
