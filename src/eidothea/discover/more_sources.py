"""Discover sources beyond the paper indexes: publisher APIs, clinical trials, datasets.

All opt-in (``eidothea discover --sources ieee springer clinicaltrials datacite``):

| source           | what                                           | needs            |
|------------------|------------------------------------------------|------------------|
| ``ieee``         | IEEE Xplore: ICRA, IROS, RA-L, T-RO, TMI, ... with abstracts | ``IEEE_API_KEY`` (free) |
| ``springer``     | Springer Nature: MICCAI (LNCS), IJCARS, ...    | ``SPRINGER_API_KEY`` (free) |
| ``clinicaltrials`` | ClinicalTrials.gov studies (stored as type ``trial``) | nothing       |
| ``datacite``     | datasets and software with DOIs                | nothing          |

IEEE and Springer matter because OpenAlex lacks abstracts for many of their papers, so probe matching
misses them; ``eidothea enrich`` uses the same keys to fill missing abstracts of papers already stored.
"""

from __future__ import annotations

import re
import urllib.parse

from eidothea import config, dates, http, querylang
from eidothea.discover.sources import ALL, Source, _json, _strip_html


def _year(s: str | None) -> int | None:
    m = re.match(r"(19|20)\d{2}", s or "")
    return int(m.group(0)) if m else None


def _last_day(month: str) -> str:
    return dates.arxiv_range(month, month)[1][6:8]


# ----------------------------------------------------------------------------------------------- IEEE Xplore
def ieee_record(a: dict) -> dict:
    authors = ((a.get("authors") or {}).get("authors") or [])
    return {"title": _strip_html(a.get("title") or ""), "doi": a.get("doi") or "",
            "abstract": _strip_html(a.get("abstract") or ""), "year": a.get("publication_year"),
            "date": a.get("publication_date") or "", "venue": a.get("publication_title") or "",
            "authors": [x.get("full_name", "") for x in authors][:30],
            "url": a.get("html_url") or (f"https://ieeexplore.ieee.org/document/{a['article_number']}"
                                         if a.get("article_number") else ""),
            "type": (a.get("content_type") or "").lower()}


class IeeeSource(Source):
    name, needs, default = "ieee", "IEEE_API_KEY (free at developer.ieee.org)", False
    URL = "https://ieeexploreapi.ieee.org/api/v1/search/articles"

    def available(self):
        return (True, "") if config.has("IEEE_API_KEY") else (False, "IEEE_API_KEY not set")

    def search(self, query, *, start, end, limit):
        q = querylang.to_europepmc(query)
        if not q:
            return []
        out = []
        while len(out) < limit:
            params = {"apikey": config.get("IEEE_API_KEY"), "format": "json", "querytext": q,
                      "start_year": start[:4], "end_year": end[:4], "max_records": min(200, limit - len(out)),
                      "start_record": len(out) + 1, "sort_field": "publication_year", "sort_order": "desc"}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            rows = data.get("articles") or []
            out += [ieee_record(a) for a in rows]
            if not rows or len(out) >= int(data.get("total_records") or 0):
                break
        return out[:limit]


# ----------------------------------------------------------------------------------------------- Springer Nature
def _springer_abstract(a) -> str:
    if isinstance(a, dict):
        parts = a.get("p") or []
        return _strip_html(" ".join(parts) if isinstance(parts, list) else str(parts))
    return _strip_html(re.sub(r"^\s*Abstract\s*", "", a or ""))


def springer_record(r: dict) -> dict:
    url = next((u.get("value") for u in r.get("url") or [] if u.get("format") in ("html", "")), "")
    authors = []
    for c in r.get("creators") or []:
        name = c.get("creator", "") if isinstance(c, dict) else str(c)
        authors.append(" ".join(reversed(name.split(", ", 1))) if name.count(",") == 1 else name)
    return {"title": _strip_html(r.get("title") or ""), "doi": r.get("doi") or "",
            "abstract": _springer_abstract(r.get("abstract")), "date": r.get("publicationDate") or "",
            "year": _year(r.get("publicationDate")), "venue": r.get("publicationName") or "",
            "authors": authors[:30], "url": url, "type": (r.get("contentType") or "").lower()}


class SpringerSource(Source):
    name, needs, default = "springer", "SPRINGER_API_KEY (free at dev.springernature.com)", False
    URL = "https://api.springernature.com/meta/v2/json"

    def available(self):
        return (True, "") if config.has("SPRINGER_API_KEY") else (False, "SPRINGER_API_KEY not set")

    def search(self, query, *, start, end, limit):
        q = querylang.to_europepmc(query)
        if not q:
            return []
        q = f"({q}) onlinedatefrom:{start}-01 onlinedateto:{end}-{_last_day(end)}"
        out = []
        while len(out) < limit:
            params = {"q": q, "api_key": config.get("SPRINGER_API_KEY"), "s": len(out) + 1,
                      "p": min(50, limit - len(out))}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            rows = data.get("records") or []
            out += [springer_record(r) for r in rows]
            total = int(((data.get("result") or [{}])[0]).get("total") or 0)
            if not rows or len(out) >= total:
                break
        return out[:limit]


# ----------------------------------------------------------------------------------------------- ClinicalTrials.gov
def trial_record(st: dict) -> dict:
    ps = st.get("protocolSection") or {}
    ident, status = ps.get("identificationModule") or {}, ps.get("statusModule") or {}
    desc = ps.get("descriptionModule") or {}
    nct = ident.get("nctId", "")
    start = (status.get("startDateStruct") or {}).get("date", "")
    conditions = (ps.get("conditionsModule") or {}).get("conditions") or []
    sponsor = ((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name", "")
    summary = desc.get("briefSummary") or ""
    if conditions:
        summary = f"{summary} Conditions: {', '.join(conditions)}."
    return {"title": ident.get("officialTitle") or ident.get("briefTitle") or "", "abstract": summary.strip(),
            "date": start, "year": _year(start), "venue": f"ClinicalTrials.gov ({status.get('overallStatus', '')})",
            "authors": [sponsor] if sponsor else [], "type": "trial",
            "url": f"https://clinicaltrials.gov/study/{nct}" if nct else ""}


class ClinicalTrialsSource(Source):
    name, default, boolean = "clinicaltrials", False, False
    URL = "https://clinicaltrials.gov/api/v2/studies"

    def search(self, query, *, start, end, limit):
        q = querylang.to_europepmc(query).replace("*", "")   # Essie syntax: AND/OR/quotes, no wildcards
        if not q:
            return []
        out, token = [], None
        while len(out) < limit:
            params = {"query.term": q, "pageSize": min(100, limit - len(out)),
                      "filter.advanced": f"AREA[StartDate]RANGE[{start}-01,{end}-{_last_day(end)}]"}
            if token:
                params["pageToken"] = token
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            out += [trial_record(s) for s in data.get("studies") or []]
            token = data.get("nextPageToken")
            if not token or not data.get("studies"):
                break
        return out[:limit]


# ----------------------------------------------------------------------------------------------- DataCite
def datacite_record(d: dict) -> dict:
    a = d.get("attributes") or {}
    abstract = next((x.get("description", "") for x in a.get("descriptions") or []
                     if x.get("descriptionType") == "Abstract"), "")
    return {"title": ((a.get("titles") or [{}])[0]).get("title", ""), "doi": a.get("doi") or "",
            "abstract": _strip_html(abstract), "year": _year(str(a.get("publicationYear") or "")),
            "date": (a.get("created") or "")[:10], "venue": a.get("publisher") or "",
            "authors": [c.get("name", "") for c in a.get("creators") or []][:30],
            "type": ((a.get("types") or {}).get("resourceTypeGeneral") or "").lower(), "url": a.get("url") or ""}


class DataCiteSource(Source):
    name, default, boolean = "datacite", False, False
    URL = "https://api.datacite.org/dois"

    def search(self, query, *, start, end, limit):
        q = querylang.to_europepmc(query)   # Elasticsearch query_string: AND/OR/quotes/wildcards
        if not q:
            return []
        q = f"({q}) AND created:[{start}-01 TO {end}-{_last_day(end)}]"
        out, page = [], 1
        while len(out) < limit:
            params = {"query": q, "page[size]": min(100, limit - len(out)), "page[number]": page,
                      "resource-type-id": "dataset,software"}
            data = _json(http.get(f"{self.URL}?{urllib.parse.urlencode(params)}", attempts=3))
            rows = data.get("data") or []
            out += [datacite_record(d) for d in rows]
            if not rows or not (data.get("links") or {}).get("next"):
                break
            page += 1
        return out[:limit]


for _cls in (IeeeSource, SpringerSource, ClinicalTrialsSource, DataCiteSource):
    ALL[_cls.name] = _cls
