"""Early-discovery feeds: papers the day they appear, before the search indexes have them.

    eidothea feeds list
    eidothea feeds scan                              # every feed; keep papers that match a probe
    eidothea feeds scan arxiv-cs.RO ieee-ral --keep-all
    eidothea feeds watch                             # what is new since the last watch, by probe
    eidothea feeds lead --days 7                     # share of recent feed papers OpenAlex does not have yet
    eidothea feeds sniff https://www.nature.com/natmachintell/   # RSS/Atom links on a page
    eidothea feeds add my-journal https://example.org/journal/rss
    eidothea feeds add-journal "IEEE Transactions on Medical Robotics and Bionics"   # finds its feed via OpenAlex
    eidothea feeds candidates                        # journals the store's papers come from, with their feeds

Search APIs (OpenAlex, Semantic Scholar, Crossref) index a paper days to weeks after it is out. The
places that publish it first are its announcement feeds: arXiv's daily RSS per category, Hugging Face
daily papers, bioRxiv/medRxiv by date, and journal tables of contents with early-access articles
(IEEE, Nature, Science, Elsevier). A feed scan reads them all in parallel (each host at its own pace,
``eidothea.http``), tags every item with every probe of every built-in set, keeps the ones that match
(``--keep-all`` keeps everything) and stores them with source ``feed:<name>``. ``watch`` then lists
what is new since the previous watch. ``lead`` measures the head start: of the feed papers seen in the
last days, how many OpenAlex does not know yet.

Kinds: ``rss`` (RSS 2.0, RSS 1.0/RDF or Atom), ``hf-daily``, ``rxiv`` (``server`` biorxiv or medrxiv,
optional ``categories``, ``days``), ``crossref-issn`` (new DOIs of a journal by ISSN). The built-in
registry is ``discover/feeds.json``; ``add`` writes to ``$EIDOTHEA_DATA/feeds.json``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import html
import json
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from eidothea import http
from eidothea.discover.run import Tagger, store_record
from eidothea.paths import data_dir
from eidothea.registry import Registry
from eidothea.store import Store, norm_arxiv, norm_doi

BUILTIN = Path(__file__).with_name("feeds.json")


REGISTRY = Registry(BUILTIN, "feeds.json", "feed")


def user_registry() -> Path:
    return REGISTRY.user_path


def registry() -> dict[str, dict]:
    return REGISTRY.entries()


# --------------------------------------------------------------------------------------------- parsing
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _text(s: str | None) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _date(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return ""
    if re.match(r"\d{4}-\d{2}-\d{2}", s):
        return s[:10]
    try:
        return email.utils.parsedate_to_datetime(s.title()).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ""


def parse_feed(xml_text: str, feed: dict | None = None) -> list[dict]:
    """Records from an RSS 2.0, RSS 1.0 (RDF) or Atom document."""
    feed = feed or {}
    root = ET.fromstring(xml_text.encode() if isinstance(xml_text, str) else xml_text)
    out = []
    for item in root.iter():
        if _local(item.tag) not in ("item", "entry"):
            continue
        f: dict[str, list[str]] = {}
        link = ""
        for child in item:
            name = _local(child.tag)
            if name == "link" and child.get("href") and child.get("rel", "alternate") == "alternate":
                link = link or child.get("href", "")
            if name == "author" and len(child):
                f.setdefault("author", []).extend(_text(c.text) for c in child if _local(c.tag) == "name")
                continue
            f.setdefault(name, []).append(child.text or "")

        def one(*names: str) -> str:
            return next((f[n][0] for n in names if f.get(n) and (f[n][0] or "").strip()), "")  # noqa: B023

        title = _text(one("title"))
        link = (link or one("link", "guid", "id") or item.get("{http://www.w3.org/1999/02/22-rdf-syntax-ns#}about",
                                                           "")).strip()
        if not title or title.lower() in ("table of contents", "front cover", "editorial board", "masthead",
                                          "cover image", "issue information"):
            continue
        desc = _text(one("encoded", "description", "summary", "abstract", "content"))
        rec: dict = {"title": title, "url": link, "venue": feed.get("venue", "")}
        arxiv = norm_arxiv(link) if "arxiv.org" in link else ""
        if arxiv:
            rec["arxiv"] = arxiv
            announce = one("announce_type").strip()
            rec["announce"] = announce
            desc = re.sub(r"^arXiv:\S+\s+Announce Type:\s*\S+\s*(Abstract:\s*)?", "", desc)
            rec["categories"] = " ".join(t.strip() for t in f.get("category", []) if t)
        authors = []
        for raw in f.get("creator", []) + f.get("author", []) + f.get("authors", []):
            authors += [a.strip() for a in re.split(r";|,\s+(?:and\s+)?|\s+and\s+", _text(raw)) if a.strip()]
        rec["authors"] = list(dict.fromkeys(authors))[:30]
        doi = norm_doi(one("doi")) or norm_doi(one("identifier")) or norm_doi(link)
        if doi:
            rec["doi"] = doi
        rec["date"] = _date(one("date", "pubdate", "published", "updated", "coverdate", "publicationdate"))
        year = re.match(r"\d{4}", rec["date"]) or re.match(r"\s*(\d{4})", one("pubyear"))
        if year:
            rec["year"] = int(year.group(1) if year.lastindex else year.group(0))
        if desc and not re.match(r"(?i)^(publication date|volume \d|author\(s\):)", desc):
            rec["abstract"] = desc
        elif desc:  # Elsevier-style "Publication date: ... Source: ... Author(s): A, B" descriptions
            m = re.search(r"Author\(s\):\s*(.+)$", desc)
            if m and not rec["authors"]:
                rec["authors"] = [a.strip() for a in m.group(1).split(",") if a.strip()][:30]
        out.append({k: v for k, v in rec.items() if v not in ("", [], None)})
    return out


def _hf_records(items: list) -> list[dict]:
    out = []
    for it in items:
        p = it.get("paper") or it
        if not p.get("title"):
            continue
        out.append({"title": _text(p["title"]), "abstract": _text(p.get("summary")), "arxiv": norm_arxiv(p.get("id")),
                    "authors": [a.get("name", "") for a in p.get("authors") or []][:30],
                    "date": _date(p.get("publishedAt") or ""), "url": f"https://huggingface.co/papers/{p.get('id')}",
                    "_signals": [("hf_upvotes", p.get("upvotes") or 0, f"https://huggingface.co/papers/{p.get('id')}")]})
    return out


def _rxiv_records(server: str, items: list, categories: list[str]) -> list[dict]:
    wanted = {c.lower() for c in categories}
    out = []
    for r in items:
        if wanted and (r.get("category") or "").lower() not in wanted:
            continue
        doi = norm_doi(r.get("doi"))
        out.append({"title": _text(r.get("title")), "abstract": _text(r.get("abstract")), "doi": doi,
                    "authors": [a.strip() for a in (r.get("authors") or "").split(";") if a.strip()][:30],
                    "date": r.get("date", ""), "venue": server, "type": "preprint",
                    "categories": r.get("category", ""), "url": f"https://www.{server}.org/content/{doi}"})
    return out


# --------------------------------------------------------------------------------------------- fetching
def fetch(feed: dict, *, days: int | None = None) -> list[dict]:
    """The current items of one feed, as store records."""
    kind = feed.get("kind", "rss")
    if kind == "rss":
        resp = http.get(feed["url"], attempts=3, quiet=True, timeout=60)
        if not resp.ok:
            raise RuntimeError(f"http {resp.status}")
        recs = parse_feed(resp.text(), feed)
        if feed.get("skip_replacements", True):  # arXiv "replace" items are old papers with a new version
            recs = [r for r in recs if not str(r.get("announce", "")).startswith("replace")]
        return recs
    if kind == "hf-daily":
        resp = http.get(feed.get("url", "https://huggingface.co/api/daily_papers?limit=100"), attempts=3, quiet=True)
        if not resp.ok:
            raise RuntimeError(f"http {resp.status}")
        return _hf_records(resp.json())
    if kind == "rxiv":
        server = feed.get("server", "biorxiv")
        n = days or feed.get("days", 2)
        end = dt.date.today()
        start = end - dt.timedelta(days=n)
        cats = feed.get("categories") or [""]

        def category(cat: str) -> list[dict]:  # the API filters by category itself, so each is a few pages
            recs, cursor = [], 0
            q = f"?category={urllib.parse.quote(cat.replace(' ', '_'))}" if cat else ""
            for _ in range(feed.get("max_pages", 10)):
                resp = http.get(f"https://api.biorxiv.org/details/{server}/{start}/{end}/{cursor}{q}",
                                attempts=3, quiet=True, timeout=90)
                if not resp.ok:
                    raise RuntimeError(f"http {resp.status}")
                data = resp.json()
                items = data.get("collection") or []
                recs += _rxiv_records(server, items, [cat] if cat else [])
                cursor += len(items)
                if not items or cursor >= int((data.get("messages") or [{}])[0].get("total") or 0):
                    break
            return recs

        with ThreadPoolExecutor(min(4, len(cats))) as pool:
            return [r for part in pool.map(category, cats) for r in part]
    if kind == "crossref-issn":
        n = days or feed.get("days", 14)
        since = (dt.date.today() - dt.timedelta(days=n)).isoformat()
        url = (f"https://api.crossref.org/journals/{feed['issn']}/works?rows=200&sort=created&order=desc"
               f"&filter=from-created-date:{since}")
        resp = http.get(url, attempts=4, quiet=True)
        if not resp.ok:
            raise RuntimeError(f"http {resp.status}")
        out = []
        for it in (resp.json().get("message") or {}).get("items") or []:
            title = _text((it.get("title") or [""])[0])
            if not title:
                continue
            parts = ((it.get("created") or {}).get("date-parts") or [[None]])[0]
            out.append({"title": title, "doi": norm_doi(it.get("DOI")), "abstract": _text(it.get("abstract")),
                        "authors": [f"{a.get('given', '')} {a.get('family', '')}".strip()
                                    for a in it.get("author") or []][:30],
                        "venue": feed.get("venue") or _text((it.get("container-title") or [""])[0]),
                        "year": parts[0], "date": "-".join(f"{p:02d}" for p in parts if p),
                        "url": it.get("URL", "")})
        return out
    if kind == "hn":
        return _hn(feed, days or feed.get("days", 3))
    if kind == "bluesky":
        return _bluesky(feed, days or feed.get("days", 7))
    if kind == "authors":
        return _authors(feed, days or feed.get("days", 30))
    raise ValueError(f"unknown feed kind {kind!r}")


ARXIV_IN_TEXT = re.compile(r"arxiv\.org/(?:abs|pdf|html)/(\d{4}\.\d{4,5})", re.I)
DOI_IN_TEXT = re.compile(r"doi\.org/(10\.\d{4,9}/[^\s\"<>]+)", re.I)


def _arxiv_records(ids: list[str]) -> dict[str, dict]:
    """Full arXiv records for ids, 50 per API request (the API is paced, one connection at a time)."""
    from eidothea import arxiv
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        for r in arxiv.lookup(ids[i:i + 50]):
            out[r["id"]] = {"title": r["title"], "arxiv": r["id"], "date": r["created"], "abstract": r["abstract"],
                            "authors": r["authors"], "categories": r["categories"], "doi": r["doi"],
                            "code": r["code"], "venue": "arXiv", "url": f"https://arxiv.org/abs/{r['id']}"}
    return out


def _doi_records(dois: list[str]) -> dict[str, dict]:
    from eidothea.discover.sources import OpenAlexSource
    recs = OpenAlexSource().by_ids(list(dict.fromkeys(dois)), key="doi") if dois else []
    return {norm_doi(r.get("doi")): r for r in recs}


def _with_signals(links: list[tuple[str, str, str, float]]) -> list[dict]:
    """``(kind, id, url, value)`` links to papers (``arxiv`` or ``doi`` ids) -> records carrying signals."""
    arx = _arxiv_records([i for k, i, _u, _v in links if k == "arxiv"])
    dois = _doi_records([i for k, i, _u, _v in links if k == "doi"])
    out: dict[str, dict] = {}
    for k, i, url, value in links:
        base = (arx if k == "arxiv" else dois).get(i)
        if not base:
            continue
        rec = out.setdefault(f"{k}:{i}", {**base, "_signals": []})
        rec["_signals"].append((url.split("|", 1)[0], value, url.split("|", 1)[1]))
    return list(out.values())


def _hn(feed: dict, days: int) -> list[dict]:
    """Hacker News stories linking arXiv papers or DOIs (Algolia's public API), with their points."""
    since = int(time.time() - days * 86400)
    links = []
    for host in feed.get("hosts", ["arxiv.org", "doi.org", "openreview.net"]):
        for page in range(feed.get("max_pages", 3)):
            q = urllib.parse.urlencode({"query": host, "tags": "story", "hitsPerPage": 100, "page": page,
                                        "numericFilters": f"created_at_i>{since},points>={feed.get('min_points', 5)}"})
            resp = http.get(f"https://hn.algolia.com/api/v1/search_by_date?{q}", attempts=3, quiet=True)
            if not resp.ok:
                raise RuntimeError(f"http {resp.status}")
            hits = resp.json().get("hits") or []
            for h in hits:
                url = h.get("url") or ""
                item = f"hn_points|https://news.ycombinator.com/item?id={h.get('objectID')}"
                m = ARXIV_IN_TEXT.search(url)
                d = DOI_IN_TEXT.search(url)
                if m:
                    links.append(("arxiv", m.group(1), item, h.get("points") or 0))
                elif d:
                    links.append(("doi", norm_doi(d.group(1)), item, h.get("points") or 0))
            if len(hits) < 100:
                break
    return _with_signals(links)


def _bluesky(feed: dict, days: int) -> list[dict]:
    """Papers linked in the recent posts of the Bluesky accounts listed in ``actors`` (public API)."""
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    links = []
    for actor in feed.get("actors", []):
        q = urllib.parse.urlencode({"actor": actor, "limit": 100, "filter": "posts_no_replies"})
        resp = http.get(f"https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed?{q}", attempts=3, quiet=True)
        if not resp.ok:
            continue
        for f in resp.json().get("feed") or []:
            post = f.get("post") or {}
            rec = post.get("record") or {}
            if (rec.get("createdAt") or "") < cutoff:
                continue
            uris = [(post.get("embed") or {}).get("external", {}).get("uri", "")]
            uris += [feat.get("uri", "") for fc in rec.get("facets") or [] for feat in fc.get("features") or []]
            text = " ".join(uris) + " " + (rec.get("text") or "")
            rkey = (post.get("uri") or "").rsplit("/", 1)[-1]
            item = f"bsky_likes|https://bsky.app/profile/{(post.get('author') or {}).get('handle', actor)}/post/{rkey}"
            for m in set(ARXIV_IN_TEXT.findall(text)):
                links.append(("arxiv", m, item, post.get("likeCount") or 0))
            for d in set(DOI_IN_TEXT.findall(text)):
                links.append(("doi", norm_doi(d.rstrip(".,)")), item, post.get("likeCount") or 0))
    return _with_signals(links)


def _authors(feed: dict, days: int) -> list[dict]:
    """New work of followed people: OpenAlex author ids (``openalex``) and arXiv author names (``arxiv``)."""
    from eidothea import arxiv
    from eidothea.discover.sources import OpenAlexSource
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    out = []
    ids = [a.rsplit("/", 1)[-1] for a in feed.get("openalex", [])]
    if ids:
        out += OpenAlexSource().pages(f"author.id:{'|'.join(ids)},from_publication_date:{since}", 500)
    names = feed.get("arxiv", [])
    if names:
        q = " OR ".join(f'au:"{n}"' for n in names)
        rows, _total = arxiv.search(f"({q})", max_results=200, sort_by="submittedDate")
        out += [{"title": r["title"], "arxiv": r["id"], "date": r["created"], "abstract": r["abstract"],
                 "authors": r["authors"], "categories": r["categories"], "doi": r["doi"], "venue": "arXiv",
                 "url": f"https://arxiv.org/abs/{r['id']}"} for r in rows if r["created"] >= since]
    return out


def scan(names: list[str], store: Store, *, keep_all: bool = False, days: int | None = None,
         run: str = "", workers: int = 8) -> dict[str, dict]:
    reg = registry()
    feeds = [reg[n] for n in names] if names else [f for f in reg.values() if f.get("default", True)]
    tagger = Tagger()
    run = run or "feeds-" + time.strftime("%Y%m%dT%H%M%S")

    def one(feed: dict) -> tuple[str, dict]:
        h = {"fetched": 0, "kept": 0, "added": 0, "error": ""}
        t0 = time.time()
        try:
            recs = fetch(feed, days=days)
        except Exception as e:
            h["error"] = str(e)[:200]
            return feed["name"], h
        h["fetched"] = len(recs)
        for rec in recs:
            rec.pop("announce", None)
            kept, added = store_record(store, tagger, rec, f"feed:{feed['name']}", run,
                                       origin=f"feed:{feed['name']}" if keep_all else "",
                                       require_match=not keep_all)
            h["kept"] += kept
            h["added"] += added
        h["seconds"] = round(time.time() - t0, 1)
        return feed["name"], h

    with ThreadPoolExecutor(max(1, min(workers, len(feeds)))) as pool:
        return dict(pool.map(one, feeds))


# --------------------------------------------------------------------------------------------- watch, lead
def _state_path() -> Path:
    return data_dir() / "watch.json"


def watch(store: Store, *, since: str = "", tag: str = "", limit: int = 200, remember: bool = True) -> dict:
    """Papers first seen in the store after ``since`` (default: the previous watch), grouped by probe."""
    state = json.loads(_state_path().read_text()) if _state_path().exists() else {}
    marks = state.get("last") if isinstance(state.get("last"), dict) else {"*": state.get("last", "")}
    since = since or marks.get(tag or "*", "")
    if not since:
        since = (dt.datetime.now() - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = store.db.execute(
        "SELECT pid FROM papers WHERE added > ? ORDER BY added DESC", (since,)).fetchall()
    groups: dict[str, list[dict]] = {}
    total = 0
    for (pid,) in rows:
        # internal origin tags (set/_snowball, set/_recommended) say how a paper came, not what it is about
        tags = [t for t in store.tags(pid) if not t.startswith("feed:") and "/_" not in t]
        if tag:
            tags = [t for t in tags if t == tag or t.startswith((tag.rstrip("/") + "/", tag))]
        if not tags:
            continue
        total += 1
        if total > limit:
            continue
        p = store.get(pid) or {}
        sources = sorted({s["source"] for s in store.sightings(pid)})
        item = {"title": p.get("title"), "id": (p.get("arxiv") and f"arxiv:{p['arxiv']}") or p.get("doi") or p.get("url") or str(pid),
                "date": p.get("date") or p.get("year"), "venue": p.get("venue") or "", "sources": sources,
                "url": p.get("url") or ""}
        groups.setdefault(tags[0], []).append(item)
    now = time.strftime("%Y-%m-%dT%H:%M:%S")
    if remember:   # one mark per tag, so watches of different sets do not hide each other's papers
        marks[tag or "*"] = now
        _state_path().parent.mkdir(parents=True, exist_ok=True)
        _state_path().write_text(json.dumps({"last": {k: v for k, v in marks.items() if v}}))
    return {"since": since, "until": now, "new_tagged": total,
            "by_probe": dict(sorted(groups.items(), key=lambda kv: -len(kv[1])))}


def paper_link(item: dict) -> str:
    pid = item.get("id") or ""
    if pid.startswith("arxiv:"):
        return f"https://arxiv.org/abs/{pid[6:]}"
    if pid.startswith("10."):
        return f"https://doi.org/{pid}"
    return item.get("url") or ""


def digest(rep: dict, *, title: str = "New papers", per_probe: int = 15) -> str:
    """A watch report as Markdown: one section per probe, newest first, each paper linked."""
    lines = [f"# {title}", "", f"{rep['new_tagged']} new papers matched a probe between {rep['since'][:16]} and "
             f"{rep['until'][:16]}.", ""]
    for probe, items in rep["by_probe"].items():
        lines += [f"## {probe} ({len(items)})", ""]
        for it in sorted(items, key=lambda i: str(i.get("date") or ""), reverse=True)[:per_probe]:
            link = paper_link(it)
            name = f"[{it['title']}]({link})" if link else it["title"]
            where = ", ".join(s.removeprefix("feed:") for s in it["sources"])
            lines.append(f"- {name} · {it.get('date') or ''} · {it.get('venue') or ''} · _{where}_".rstrip(" ·"))
        if len(items) > per_probe:
            lines.append(f"- … and {len(items) - per_probe} more (`eidothea store search --tag {probe}`)")
        lines.append("")
    if not rep["by_probe"]:
        lines.append("Nothing new matched a probe.")
    return "\n".join(lines)


def lead(store: Store, *, days: int = 7, sample: int = 200) -> dict:
    """Of the feed papers added in the last ``days``, the share OpenAlex does not know yet."""
    since = (dt.datetime.now() - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    rows = store.db.execute(
        "SELECT DISTINCT p.pid, p.doi, p.arxiv, p.openalex FROM papers p JOIN seen s ON s.pid=p.pid "
        "WHERE s.source LIKE 'feed:%' AND p.added > ? ORDER BY p.added DESC LIMIT ?", (since, sample)).fetchall()
    dois = {}
    for pid, doi, arxiv, _oa in rows:
        d = doi or (f"10.48550/arxiv.{arxiv}" if arxiv else "")
        if d:
            dois[d.lower()] = pid
    known: set[str] = set()
    keys = list(dois)
    for i in range(0, len(keys), 50):
        chunk = keys[i:i + 50]
        url = ("https://api.openalex.org/works?per_page=50&select=doi&filter=doi:" +
               "|".join(urllib.parse.quote(d, safe="/.") for d in chunk))
        resp = http.get(url, attempts=3, quiet=True)
        if resp.ok:
            known |= {norm_doi(w.get("doi")).lower() for w in resp.json().get("results") or []}
    missing = [d for d in keys if d not in known]
    return {"days": days, "feed_papers": len(rows), "checked": len(keys), "in_openalex": len(keys) - len(missing),
            "not_yet_in_openalex": len(missing), "lead_share": round(len(missing) / len(keys), 3) if keys else None,
            "examples": missing[:10]}


# --------------------------------------------------------------------------------------------- finding feeds
def sniff(url: str) -> list[dict]:
    """RSS and Atom links a page advertises (``<link rel="alternate" type="application/rss+xml">``)."""
    resp = http.get(url, attempts=2, quiet=True)
    if not resp.ok:
        return []
    out = []
    for tag in re.findall(r"<link\b[^>]*>", resp.text(), flags=re.I):
        attrs = {k.lower(): html.unescape(v) for k, v in re.findall(r'(\w+)\s*=\s*["\']([^"\']*)["\']', tag)}
        if "alternate" in attrs.get("rel", "").lower() and re.search(r"rss|atom", attrs.get("type", ""), re.I):
            out.append({"url": urllib.parse.urljoin(url, attrs.get("href", "")), "title": attrs.get("title", "")})
    return out


def feed_for_source(source: dict) -> str:
    """A table-of-contents feed for an OpenAlex source (journal) record, from its homepage and ISSN."""
    home = source.get("homepage_url") or ""
    pu = re.search(r"punumber=(\d+)", home)
    if pu:
        return f"https://ieeexplore.ieee.org/rss/TOC{pu.group(1)}.XML"
    m = re.match(r"https?://(?:www\.)?nature\.com/([a-z0-9-]+)/?$", home)
    if m:
        return f"https://www.nature.com/{m.group(1)}.rss"
    issns = (source.get("ids") or {}).get("issn") or source.get("issn") or []
    if "sciencedirect" in home or "elsevier" in home or "cell.com" in home:
        for issn in issns:
            return f"https://rss.sciencedirect.com/publication/science/{issn.replace('-', '')}"
    if home:
        found = sniff(home)
        if found:
            return found[0]["url"]
    return ""


def find_journal(name: str) -> dict:
    q = urllib.parse.quote(name)
    resp = http.get(f"https://api.openalex.org/sources?search={q}&per_page=1"
                    "&select=id,display_name,homepage_url,ids,type", attempts=3, quiet=True)
    res = resp.json().get("results") if resp.ok else []
    return res[0] if res else {}


def candidates(store: Store, limit: int = 20) -> list[dict]:
    """Journals the store's tagged papers come from that have no feed registered yet."""
    reg = registry()
    have = {(f.get("venue") or "").lower() for f in reg.values()} | {f.get("url", "") for f in reg.values()}
    rows = store.db.execute(
        "SELECT venue, count(*) n FROM papers WHERE venue != '' AND pid IN (SELECT pid FROM seen WHERE tag != '') "
        "AND lower(venue) NOT LIKE '%arxiv%' AND lower(venue) NOT LIKE '%rxiv%' "
        "GROUP BY venue ORDER BY n DESC LIMIT ?", (limit * 3,)).fetchall()
    out = []
    for venue, n in rows:
        if venue.lower() in have or len(out) >= limit:
            continue
        src = find_journal(venue)
        if not src or src.get("type") not in ("journal", None):
            continue
        url = feed_for_source(src)
        if url and url not in have:
            out.append({"venue": src.get("display_name") or venue, "papers": n, "feed": url})
    return out


# --------------------------------------------------------------------------------------------- CLI
def _save_user(entry: dict) -> None:
    REGISTRY.add(entry)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea feeds", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", help="paper store (default: $EIDOTHEA_DATA/papers.db)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    s = sub.add_parser("scan")
    s.add_argument("names", nargs="*", help="feeds to read (default: every default feed)")
    s.add_argument("--keep-all", action="store_true", help="keep items that match no probe too")
    s.add_argument("--days", type=int, help="window for date-based feeds (bioRxiv/medRxiv, Crossref)")
    w = sub.add_parser("watch")
    w.add_argument("--scan", action="store_true", help="scan the default feeds first")
    w.add_argument("--since", default="", help="ISO time (default: the previous watch)")
    w.add_argument("--tag", default="", help="only this probe or set (e.g. medical_robotics)")
    w.add_argument("--limit", type=int, default=200)
    w.add_argument("--peek", action="store_true", help="do not move the watch mark")
    w.add_argument("--json", action="store_true")
    w.add_argument("--markdown", metavar="FILE", help="also write the report as a Markdown digest")
    w.add_argument("--title", default="", help="digest title")
    le = sub.add_parser("lead")
    le.add_argument("--days", type=int, default=7)
    le.add_argument("--sample", type=int, default=200)
    sub.add_parser("sniff").add_argument("url")
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("url")
    a.add_argument("--venue", default="")
    j = sub.add_parser("add-journal", help="a journal's table-of-contents feed, found via its OpenAlex record")
    j.add_argument("journal")
    j.add_argument("--name", default="")
    b = sub.add_parser("add-bluesky", help="papers linked by these Bluesky accounts (handles)")
    b.add_argument("name")
    b.add_argument("handles", nargs="+")
    au = sub.add_parser("add-author", help="follow a researcher: new papers by them (OpenAlex and arXiv)")
    au.add_argument("author", help="the person's name")
    au.add_argument("--feed", default="authors", help="feed to add them to (default: authors)")
    sub.add_parser("remove").add_argument("name")
    c = sub.add_parser("candidates")
    c.add_argument("--limit", type=int, default=15)
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for f in registry().values():
            where = f.get("url") or f.get("server") or f.get("issn") or ""
            print(f"{f['name']:<26} {f.get('kind', 'rss'):<13} {where}")
        return 0
    if args.cmd == "sniff":
        print(json.dumps(sniff(args.url), indent=1))
        return 0
    if args.cmd == "add":
        _save_user({"name": args.name, "kind": "rss", "url": args.url, "venue": args.venue})
        print(f"added {args.name} to {user_registry()}")
        return 0
    if args.cmd == "add-journal":
        src = find_journal(args.journal)
        url = feed_for_source(src) if src else ""
        if not url:
            print(f"no feed found for {args.journal!r}; try `eidothea feeds sniff <journal page>`", file=sys.stderr)
            return 1
        name = args.name or _slug(src.get("display_name") or args.journal)
        _save_user({"name": name, "kind": "rss", "url": url, "venue": src.get("display_name", "")})
        print(f"added {name}: {url}")
        return 0
    if args.cmd == "add-bluesky":
        _save_user({"name": args.name, "kind": "bluesky", "actors": args.handles})
        print(f"added {args.name}: {', '.join(args.handles)}")
        return 0
    if args.cmd == "add-author":
        q = urllib.parse.urlencode({"search": args.author, "per_page": 5,
                                    "select": "id,display_name,works_count,last_known_institutions"})
        resp = http.get(f"https://api.openalex.org/authors?{q}", attempts=3)
        hits = resp.json().get("results") if resp.ok else []
        for h in hits:
            inst = ", ".join(i.get("display_name", "") for i in h.get("last_known_institutions") or [])
            print(f"  {h['id'].rsplit('/', 1)[-1]}  {h['works_count']:>5} works  {h['display_name']}  {inst}")
        entry = REGISTRY.entries().get(args.feed) or {"name": args.feed, "kind": "authors", "openalex": [], "arxiv": []}
        if entry.get("kind") != "authors":
            print(f"{args.feed} is not an authors feed", file=sys.stderr)
            return 1
        if hits:
            entry["openalex"] = list(dict.fromkeys([*entry.get("openalex", []), hits[0]["id"].rsplit("/", 1)[-1]]))
        entry["arxiv"] = list(dict.fromkeys([*entry.get("arxiv", []), args.author]))
        _save_user(entry)
        print(f"following {args.author} in feed {args.feed}" + ("" if hits else " (arXiv only: not found in OpenAlex)") +
              "; if the first OpenAlex match is the wrong person, edit the feed in " + str(user_registry()))
        return 0
    if args.cmd == "remove":
        if not REGISTRY.remove(args.name):
            print(f"{args.name} is not in {user_registry()} (built-in feeds cannot be removed)", file=sys.stderr)
            return 1
        return 0

    store = Store(args.store)
    try:
        if args.cmd == "candidates":
            for cnd in candidates(store, args.limit):
                print(f"{cnd['papers']:>5}  {cnd['venue']:<60} {cnd['feed']}")
            return 0
        if args.cmd == "lead":
            print(json.dumps(lead(store, days=args.days, sample=args.sample), indent=1))
            return 0
        if args.cmd == "scan" or (args.cmd == "watch" and args.scan):
            t0 = time.time()
            health = scan(getattr(args, "names", []) or [], store, keep_all=getattr(args, "keep_all", False),
                          days=getattr(args, "days", None))
            print(f"{'feed':<26} {'fetched':>7} {'kept':>6} {'added':>6}  error", file=sys.stderr)
            for name, h in health.items():
                print(f"{name:<26} {h['fetched']:>7} {h['kept']:>6} {h['added']:>6}  {h['error']}", file=sys.stderr)
            print(f"{sum(h['added'] for h in health.values())} new papers in {time.time() - t0:.0f}s",
                  file=sys.stderr)
            if args.cmd == "scan":
                return 0
        rep = watch(store, since=args.since, tag=args.tag, limit=args.limit, remember=not args.peek)
        if args.markdown:
            title = args.title or f"New papers{': ' + args.tag if args.tag else ''} ({time.strftime('%Y-%m-%d')})"
            Path(args.markdown).write_text(digest(rep, title=title))
        if args.json:
            print(json.dumps(rep, indent=1, ensure_ascii=False))
            return 0
        print(f"{rep['new_tagged']} new tagged papers since {rep['since']}")
        for probe, items in rep["by_probe"].items():
            print(f"\n## {probe} ({len(items)})")
            for it in items:
                print(f"- {it['title']}  [{it['id']}] {it['date'] or ''} {', '.join(it['sources'])}")
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    sys.exit(main())
