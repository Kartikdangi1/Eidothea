"""Search sources for discovery. Each takes an arXiv-syntax probe and returns paper records.

| source     | coverage                                    | needs                                        |
|------------|---------------------------------------------|----------------------------------------------|
| arxiv      | arXiv preprints                             | nothing                                      |
| openalex   | ~250M works: journals, conferences, preprints | nothing (``OPENALEX_API_KEY`` raises limits) |
| s2         | Semantic Scholar, ~200M papers              | nothing (``S2_API_KEY`` avoids 429s)         |
| europepmc  | PubMed, PMC, bioRxiv/medRxiv preprints      | nothing                                      |
| crossref   | every DOI (keyword search, filtered locally)| nothing                                      |
| dblp       | computer-science venues                     | nothing; reports DBLP's bot check if shown   |
| scholar    | Google Scholar through SerpAPI              | ``SERPAPI_KEY`` (paid service)               |

Google Scholar is not scraped: its robots.txt disallows ``/scholar`` and it blocks automated clients.
Use SerpAPI, or export from Scholar and ``eidothea import-refs`` the file.

A record uses the store's fields (``eidothea.store.FIELDS``) plus ``refs`` (OpenAlex ids it cites) when known.
"""

from __future__ import annotations

import re
import threading
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from eidothea import arxiv, config, dates, http, querylang


class Blocked(RuntimeError):
    """The source answered with a bot check or a ban: reported, never bypassed."""


class Source:
    name = ""
    needs = "nothing"
    boolean = True          # applies the probe's boolean logic server-side
    default = True          # part of a plain ``eidothea discover`` run

    def available(self) -> tuple[bool, str]:
        return True, ""

    def search(self, query: str, *, start: str, end: str, limit: int) -> list[dict]:
        raise NotImplementedError


def _contact_email() -> str:
    return config.contact_email()


def _json(resp: http.Response) -> dict:
    if resp.status in (202, 403) or (resp.body[:200].lstrip().startswith(b"<") and b"bot" in resp.body[:4000].lower()):
        raise Blocked(f"http {resp.status}: bot check")
    if not resp.ok:
        raise RuntimeError(f"http {resp.status}: {resp.text()[:160]}")
    return resp.json()


# ---------------------------------------------------------------------------------------------------- arXiv

class ArxivSource(Source):
    name = "arxiv"
    workers = 1     # arXiv's API terms: one connection at a time (eidothea.http enforces it as well)

    def search(self, query, *, start, end, limit):
        lo, hi = dates.arxiv_range(start, end)
        out = []
        while len(out) < limit:
            rows, total = arxiv.search(f"({query}) AND submittedDate:[{lo} TO {hi}]", start=len(out),
                                       max_results=min(1000, limit - len(out)))   # fewer 3 s waits
            out += [{"title": r["title"], "arxiv": r["id"], "date": r["created"], "abstract": r["abstract"],
                     "authors": r["authors"], "categories": r["categories"], "doi": r["doi"], "code": r["code"],
                     "venue": "arXiv", "url": f"https://arxiv.org/abs/{r['id']}"} for r in rows]
            if not rows or len(out) >= total:
                break
        return out


# ------------------------------------------------------------------------------------------------- OpenAlex

OPENALEX = "https://api.openalex.org/works"
OPENALEX_SELECT = ("id,doi,title,publication_year,publication_date,primary_location,ids,cited_by_count,authorships,"
                   "abstract_inverted_index,type,best_oa_location,locations,referenced_works")


def openalex_params(**extra) -> dict:
    p = {"select": OPENALEX_SELECT, **extra}
    if _contact_email():
        p["mailto"] = _contact_email()
    if config.has("OPENALEX_API_KEY"):
        p["api_key"] = config.get("OPENALEX_API_KEY")
    return p


def openalex_record(w: dict) -> dict:
    inv = w.get("abstract_inverted_index") or {}
    words = sorted(((i, word) for word, idx in inv.items() for i in idx))
    ids = w.get("ids") or {}
    arx = ids.get("arxiv") or next((loc.get("landing_page_url") for loc in w.get("locations") or []
                                    if "arxiv.org" in (loc.get("landing_page_url") or "")), "")
    src = ((w.get("primary_location") or {}).get("source") or {})
    best = w.get("best_oa_location") or {}
    return {"title": w.get("title") or "", "doi": w.get("doi") or "", "arxiv": arx or "", "openalex": w.get("id", ""),
            "pmid": (ids.get("pmid") or "").rsplit("/", 1)[-1], "year": w.get("publication_year"),
            "date": w.get("publication_date") or "", "venue": src.get("display_name") or "", "type": w.get("type"),
            "authors": [(a.get("author") or {}).get("display_name", "") for a in w.get("authorships") or []][:30],
            "abstract": " ".join(word for _i, word in words), "cited_by": w.get("cited_by_count"),
            "url": (w.get("primary_location") or {}).get("landing_page_url") or w.get("doi") or "",
            "pdf_url": best.get("pdf_url") or "",
            "refs": [r.rsplit("/", 1)[-1] for r in w.get("referenced_works") or []]}


class OpenAlexSource(Source):
    name = "openalex"
    needs = "nothing (OPENALEX_API_KEY optional; EIDOTHEA_CONTACT email recommended)"

    workers = 6

    def __init__(self) -> None:
        self.cost = 0.0
        self._lock = threading.Lock()

    def get(self, cache: float = 0, **params) -> dict:
        resp = http.get(f"{OPENALEX}?{urllib.parse.urlencode(openalex_params(**params), safe=':|,()')}", attempts=5,
                        cache=cache)
        data = _json(resp)
        with self._lock:
            self.cost += float((data.get("meta") or {}).get("cost_usd") or 0)
        return data

    def pages(self, filters: str, limit: int, sort: str = "", cache: float = 0) -> list[dict]:
        """Up to ``limit`` records. Cursor paging needs an API key; without one, ``page=`` paging is used
        (OpenAlex serves the first 10,000 results that way). Records fetched before a failing page are kept."""
        out: list[dict] = []
        cursor = "*" if config.has("OPENALEX_API_KEY") else None
        page = 1
        while len(out) < limit:
            params = {"filter": filters, "per-page": min(200, max(1, limit - len(out)))}
            if cursor:
                params["cursor"] = cursor
            else:
                params["page"] = page
            if sort:
                params["sort"] = sort
            try:
                data = self.get(cache=cache, **params)
            except (RuntimeError, Blocked):
                if out:
                    break
                raise
            rows = data.get("results") or []
            out += [openalex_record(w) for w in rows]
            meta = data.get("meta") or {}
            if not rows or len(out) >= (meta.get("count") or 0) or (not cursor and page * params["per-page"] >= 10000):
                break
            if cursor:
                cursor = meta.get("next_cursor")
                if not cursor:
                    break
            page += 1
        return out[:limit]

    def search(self, query, *, start, end, limit):
        q = querylang.to_openalex(query).replace(",", " ")
        if not q:
            return []
        y, m = map(int, end.split("-"))
        last = dates.arxiv_range(end, end)[1][6:8]
        filters = (f"title_and_abstract.search:{q},from_publication_date:{start}-01,"
                   f"to_publication_date:{y}-{m:02d}-{last}")
        return self.pages(filters, limit)

    def by_ids(self, ids: list[str], key: str = "openalex") -> list[dict]:
        """Records for OpenAlex ids (``W...``) or DOIs (``key='doi'``): 100 per request (OpenAlex's OR limit),
        several requests at once (the host's pace still applies)."""
        chunks = ["|".join(ids[i:i + 100]) for i in range(0, len(ids), 100)]
        with ThreadPoolExecutor(max_workers=6) as pool:
            parts = list(pool.map(lambda c: self.pages(f"{key}:{c}", 200, cache=DAY), chunks))
        return [r for part in parts for r in part]

    def citing(self, openalex_id: str, limit: int) -> list[dict]:
        return self.pages(f"cites:{openalex_id}", limit, sort="cited_by_count:desc", cache=DAY)


# ----------------------------------------------------------------------------------------- Semantic Scholar

DAY = 86400.0   # how long stable lookups (works by id, citing lists) are reused from the response cache
S2_FIELDS = "title,year,publicationDate,externalIds,venue,authors,abstract,citationCount,openAccessPdf,url"


def s2_record(p: dict) -> dict:
    """A store record from a Semantic Scholar paper object."""
    ext = p.get("externalIds") or {}
    return {"title": p.get("title") or "", "s2": p.get("paperId"), "doi": ext.get("DOI") or "",
            "arxiv": ext.get("ArXiv") or "", "pmid": str(ext.get("PubMed") or ""),
            "year": p.get("year"), "date": p.get("publicationDate") or "", "venue": p.get("venue"),
            "authors": [a.get("name", "") for a in p.get("authors") or []][:30],
            "abstract": p.get("abstract") or "", "cited_by": p.get("citationCount"),
            "pdf_url": (p.get("openAccessPdf") or {}).get("url") or "", "url": p.get("url")}


class SemanticScholarSource(Source):
    name = "s2"
    needs = "nothing (S2_API_KEY avoids rate limits)"
    URL = "https://api.semanticscholar.org/graph/v1/paper/search/bulk"

    def search(self, query, *, start, end, limit):
        q = querylang.to_semantic_scholar(query)
        if not q:
            return []
        headers = config.s2_headers()
        params = {"query": q, "fields": S2_FIELDS,
                  "publicationDateOrYear": f"{start}:{end}"}
        out, token = [], None
        while len(out) < limit:
            if token:
                params["token"] = token
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", headers=headers, attempts=4))
            out += [s2_record(p) for p in data.get("data") or []]
            token = data.get("token")
            if not token or not data.get("data"):
                break
        return out[:limit]


# ---------------------------------------------------------------------------------------------- Europe PMC

class EuropePmcSource(Source):
    name = "europepmc"
    URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    def search(self, query, *, start, end, limit):
        q = querylang.to_europepmc(query)
        if not q:
            return []
        last = dates.arxiv_range(end, end)[1][6:8]
        full = f"({q}) AND FIRST_PDATE:[{start}-01 TO {end}-{last}]"
        out, cursor = [], "*"
        while len(out) < limit:
            params = {"query": full, "format": "json", "resultType": "core", "pageSize": min(1000, limit - len(out)),
                      "cursorMark": cursor}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=4))
            rows = (data.get("resultList") or {}).get("result") or []
            for r in rows:
                journal = ((r.get("journalInfo") or {}).get("journal") or {}).get("title") or \
                    (r.get("bookOrReportDetails") or {}).get("publisher") or ""
                out.append({"title": r.get("title") or "", "doi": r.get("doi") or "", "pmid": r.get("pmid") or "",
                            "year": r.get("pubYear"), "date": r.get("firstPublicationDate") or "", "venue": journal,
                            "authors": [a.strip() for a in (r.get("authorString") or "").split(",") if a.strip()][:30],
                            "abstract": re.sub(r"<[^>]+>", " ", r.get("abstractText") or ""),
                            "cited_by": r.get("citedByCount"), "type": "preprint" if r.get("source") == "PPR" else "",
                            "url": f"https://europepmc.org/article/{r.get('source')}/{r.get('id')}"})
            nxt = data.get("nextCursorMark")
            if not rows or not nxt or nxt == cursor:
                break
            cursor = nxt
        return out[:limit]


# ------------------------------------------------------------------------------------------------ Crossref

class CrossrefSource(Source):
    name = "crossref"
    boolean = False
    default = False
    URL = "https://api.crossref.org/works"

    def search(self, query, *, start, end, limit):
        kw = querylang.keywords(query)
        params = {"query.bibliographic": kw, "rows": min(1000, limit),
                  "filter": f"from-pub-date:{start},until-pub-date:{end}",
                  "select": "DOI,title,author,issued,container-title,abstract,is-referenced-by-count,type,URL"}
        if _contact_email():
            params["mailto"] = _contact_email()
        data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=4))
        out = []
        for it in (data.get("message") or {}).get("items") or []:
            parts = ((it.get("issued") or {}).get("date-parts") or [[None]])[0]
            out.append({"title": " ".join(it.get("title") or []), "doi": it.get("DOI") or "",
                        "year": parts[0] if parts else None, "venue": " ".join(it.get("container-title") or []),
                        "authors": [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in it.get("author") or []][:30],
                        "abstract": re.sub(r"<[^>]+>", " ", it.get("abstract") or ""), "type": it.get("type"),
                        "cited_by": it.get("is-referenced-by-count"), "url": it.get("URL")})
        return out


# ---------------------------------------------------------------------------------------------------- DBLP

class DblpSource(Source):
    name = "dblp"
    boolean = False
    default = False
    URL = "https://dblp.org/search/publ/api"

    def search(self, query, *, start, end, limit):
        kw = querylang.keywords(query)
        data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode({'q': kw, 'format': 'json', 'h': min(1000, limit)})}",
                              attempts=2))
        hits = (((data.get("result") or {}).get("hits") or {}).get("hit")) or []
        y0, y1 = int(start[:4]), int(end[:4])
        out = []
        for h in hits:
            info = h.get("info") or {}
            year = int(info.get("year") or 0)
            if year and not y0 <= year <= y1:
                continue
            authors = (info.get("authors") or {}).get("author") or []
            authors = authors if isinstance(authors, list) else [authors]
            out.append({"title": info.get("title") or "", "doi": info.get("doi") or "", "year": year or None,
                        "venue": info.get("venue") if isinstance(info.get("venue"), str) else "",
                        "authors": [a.get("text", "") if isinstance(a, dict) else str(a) for a in authors][:30],
                        "url": info.get("ee") if isinstance(info.get("ee"), str) else info.get("url")})
        return out


# --------------------------------------------------------------------------------- Google Scholar (SerpAPI)

class ScholarSource(Source):
    """Google Scholar results through SerpAPI (paid; ``SERPAPI_KEY``). Scholar itself is never scraped."""

    name = "scholar"
    needs = "SERPAPI_KEY (SerpAPI, paid); or export from Scholar and use import-refs"
    boolean = False
    default = False
    URL = "https://serpapi.com/search.json"

    def available(self):
        return (True, "") if config.has("SERPAPI_KEY") else (False, "SERPAPI_KEY not set")

    def search(self, query, *, start, end, limit):
        kw = querylang.keywords(query)
        out = []
        for offset in range(0, limit, 20):
            params = {"engine": "google_scholar", "q": kw, "as_ylo": start[:4], "as_yhi": end[:4], "num": 20,
                      "start": offset, "api_key": config.get("SERPAPI_KEY")}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            rows = data.get("organic_results") or []
            for r in rows:
                summary = (r.get("publication_info") or {}).get("summary") or ""
                year = re.search(r"\b(19|20)\d{2}\b", summary)
                pdf = next((x.get("link") for x in r.get("resources") or [] if x.get("file_format") == "PDF"), "")
                out.append({"title": r.get("title") or "", "url": r.get("link") or "", "arxiv": r.get("link") or "",
                            "doi": r.get("link") or "", "year": int(year.group(0)) if year else None,
                            "authors": [a.get("name", "") for a in (r.get("publication_info") or {}).get("authors") or []],
                            "venue": summary.split(" - ")[1].rsplit(",", 1)[0].strip() if summary.count(" - ") >= 1 else "",
                            "abstract": r.get("snippet") or "", "pdf_url": pdf,
                            "cited_by": ((r.get("inline_links") or {}).get("cited_by") or {}).get("total")})
            if len(rows) < 20:
                break
        return out[:limit]


# ----------------------------------------------------------------------------------- more platforms

def _strip_html(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


class OpenReviewSource(Source):
    """OpenReview submissions, workshop papers and accepted papers, often months before proceedings."""

    name = "openreview"
    boolean = False         # loose keyword search: the probe is applied locally
    URL = "https://api2.openreview.net/notes/search"

    def search(self, query, *, start, end, limit):
        kw = querylang.keywords(query).replace('"', "")
        y0, y1 = int(start[:4]), int(end[:4])
        out, offset = [], 0
        while len(out) < limit and offset < 2000:
            params = {"term": kw, "source": "forum", "limit": min(1000, limit), "offset": offset}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            notes = data.get("notes") or []
            for n in notes:
                c = n.get("content") or {}
                v = lambda k: (c.get(k) or {}).get("value") if isinstance(c.get(k), dict) else c.get(k)  # noqa: B023, E731
                year = int(time.strftime("%Y", time.gmtime((n.get("cdate") or n.get("tcdate") or 0) / 1000))) \
                    if n.get("cdate") or n.get("tcdate") else None
                if not v("title") or (year and not y0 <= year <= y1):
                    continue
                pdf = v("pdf") or ""
                out.append({"title": v("title"), "abstract": v("abstract") or "", "authors": v("authors") or [],
                            "venue": v("venue") or "", "year": year, "url": f"https://openreview.net/forum?id={n['forum']}",
                            "pdf_url": f"https://openreview.net{pdf}" if pdf.startswith("/") else pdf,
                            "type": "submission" if "submitted" in (v("venue") or "").lower() else ""})
            if len(notes) < params["limit"]:
                break
            offset += len(notes)
        return out[:limit]


class PreprintServersSource(Source):
    """Preprints on every server that registers Crossref DOIs: TechRxiv, Research Square, SSRN, ChemRxiv,
    Preprints.org, bioRxiv, medRxiv, engrXiv, Authorea, ... in one query (Crossref ``posted-content``)."""

    name = "preprints"
    boolean = False
    URL = "https://api.crossref.org/works"

    def search(self, query, *, start, end, limit):
        last = dates.arxiv_range(end, end)[1][6:8]
        params = {"query.bibliographic": querylang.keywords(query), "rows": min(1000, limit),
                  "filter": f"type:posted-content,from-posted-date:{start}-01,until-posted-date:{end}-{last}",
                  "select": "DOI,title,author,posted,abstract,publisher,group-title,URL,is-referenced-by-count"}
        if _contact_email():
            params["mailto"] = _contact_email()
        data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=4))
        out = []
        for it in (data.get("message") or {}).get("items") or []:
            parts = ((it.get("posted") or {}).get("date-parts") or [[None]])[0]
            out.append({"title": " ".join(it.get("title") or []), "doi": it.get("DOI") or "",
                        "year": parts[0] if parts else None,
                        "date": "-".join(f"{x:02d}" for x in parts) if parts and all(parts) else "",
                        "venue": it.get("group-title") or it.get("publisher") or "", "type": "preprint",
                        "authors": [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in it.get("author") or []][:30],
                        "abstract": _strip_html(it.get("abstract") or ""), "url": it.get("URL"),
                        "cited_by": it.get("is-referenced-by-count")})
        return out


class HalSource(Source):
    """HAL, the French national open archive (also hosts many European theses and conference papers)."""

    name = "hal"
    boolean = False
    default = False
    URL = "https://api.archives-ouvertes.fr/search/"

    def search(self, query, *, start, end, limit):
        params = {"q": querylang.to_europepmc(query), "rows": min(1000, limit), "wt": "json",
                  "fq": f"producedDateY_i:[{start[:4]} TO {end[:4]}]",
                  "fl": "title_s,en_title_s,abstract_s,en_abstract_s,doiId_s,arxivId_s,producedDate_s,uri_s,"
                        "fileMain_s,authFullName_s,journalTitle_s,conferenceTitle_s"}
        data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
        out = []
        for d in (data.get("response") or {}).get("docs") or []:
            first = lambda k: (d.get(k) or [""])[0] if isinstance(d.get(k), list) else d.get(k) or ""  # noqa: B023, E731
            out.append({"title": first("en_title_s") or first("title_s"), "abstract": first("en_abstract_s") or
                        first("abstract_s"), "doi": d.get("doiId_s") or "", "arxiv": d.get("arxivId_s") or "",
                        "date": d.get("producedDate_s") or "", "authors": d.get("authFullName_s") or [],
                        "venue": d.get("journalTitle_s") or d.get("conferenceTitle_s") or "HAL",
                        "url": d.get("uri_s") or "", "pdf_url": d.get("fileMain_s") or ""})
        return out


class DoajSource(Source):
    """DOAJ: articles of fully open-access journals, each with a free full text."""

    name = "doaj"
    boolean = False
    default = False
    URL = "https://doaj.org/api/search/articles/"

    def search(self, query, *, start, end, limit):
        q = f"({querylang.to_europepmc(query)}) AND bibjson.year:[{start[:4]} TO {end[:4]}]"
        out, page = [], 1
        while len(out) < limit:
            data = _json(http.get(f"{self.URL}{urllib.parse.quote(q)}?pageSize=100&page={page}", attempts=3))
            rows = data.get("results") or []
            for r in rows:
                b = r.get("bibjson") or {}
                ids = {i.get("type"): i.get("id") for i in b.get("identifier") or []}
                link = next((x.get("url") for x in b.get("link") or [] if x.get("type") == "fulltext"), "")
                out.append({"title": b.get("title") or "", "abstract": _strip_html(b.get("abstract") or ""),
                            "doi": ids.get("doi") or "", "year": b.get("year"),
                            "venue": (b.get("journal") or {}).get("title") or "",
                            "authors": [a.get("name", "") for a in b.get("author") or []][:30], "url": link})
            if len(rows) < 100:
                break
            page += 1
        return out[:limit]


class ZenodoSource(Source):
    """Zenodo: CERN's open repository for papers, preprints, theses and reports."""

    name = "zenodo"
    boolean = False
    default = False
    URL = "https://zenodo.org/api/records"

    def search(self, query, *, start, end, limit):
        q = f"({querylang.to_europepmc(query)}) AND publication_date:[{start}-01 TO {end}-28]"
        out, hits = [], []
        for page in range(1, min(8, -(-limit // 25)) + 1):     # 25 a page without a token
            params = {"q": q, "type": "publication", "size": 25, "page": page, "sort": "mostrecent"}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            rows = (data.get("hits") or {}).get("hits") or []
            hits += rows
            if len(rows) < 25:
                break
        for h in hits:
            m = h.get("metadata") or {}
            out.append({"title": m.get("title") or "", "abstract": _strip_html(m.get("description") or ""),
                        "doi": h.get("doi") or m.get("doi") or "", "date": m.get("publication_date") or "",
                        "authors": [c.get("name", "") for c in m.get("creators") or []][:30],
                        "venue": (m.get("journal") or {}).get("title") or "Zenodo",
                        "url": (h.get("links") or {}).get("self_html") or ""})
        return out


class OsfPreprintsSource(Source):
    """OSF Preprints: SocArXiv, PsyArXiv, engrXiv, EarthArXiv, MetaArXiv and other OSF-hosted servers."""

    name = "osf"
    boolean = False
    default = False
    URL = "https://api.osf.io/v2/preprints/"

    def search(self, query, *, start, end, limit):
        words = [w.strip('"') for w in re.findall(r'"[^"]+"|\S+', querylang.keywords(query))][:3]
        out = []
        for w in words:          # OSF filters by title only: one request per main term
            params = {"filter[title]": w, "filter[date_created][gte]": f"{start}-01", "page[size]": 100}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            for p in data.get("data") or []:
                a = p.get("attributes") or {}
                out.append({"title": a.get("title") or "", "abstract": a.get("description") or "",
                            "doi": a.get("doi") or "", "date": (a.get("date_published") or a.get("date_created") or "")[:10],
                            "venue": ((p.get("relationships") or {}).get("provider") or {}).get("data", {}).get("id", "OSF"),
                            "type": "preprint", "url": (p.get("links") or {}).get("html") or ""})
        return out[:limit]


ALL = {s.name: s for s in (ArxivSource, OpenAlexSource, SemanticScholarSource, EuropePmcSource, OpenReviewSource,
                           PreprintServersSource, CrossrefSource, HalSource, DoajSource, ZenodoSource, OsfPreprintsSource,
                           DblpSource, ScholarSource)}


from eidothea.discover import more_sources as _more  # noqa: E402,F401  (registers ieee, springer, ...)


def make(names: list[str] | None = None) -> list[Source]:
    names = names or [n for n, cls in ALL.items() if cls.default]
    unknown = [n for n in names if n not in ALL]
    if unknown:
        raise ValueError(f"unknown sources: {', '.join(unknown)} (known: {', '.join(ALL)})")
    return [ALL[n]() for n in names]
