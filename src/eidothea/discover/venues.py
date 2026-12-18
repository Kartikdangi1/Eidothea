"""Venues: proceedings and journal sites scanned completely, not searched by keyword.

    eidothea venues list
    eidothea venues scan corl-2024                        # every paper of CoRL 2024 into the store
    eidothea venues scan cvpr-2024 --max-papers 300
    eidothea venues sniff https://proceedings.mlr.press/v202/       # what is this site, how to read it
    eidothea venues add icml-2023 https://proceedings.mlr.press/v202/ --links '^https://proceedings\\.mlr\\.press/v202/[^/]+\\.html$'
    eidothea venues test icml-2023                        # index + two paper pages, nothing stored
    eidothea venues add-openalex iros-2025 "Intelligent Robots and Systems" --year 2025   # paywalled sites: via OpenAlex
    eidothea venues candidates                            # venues the store's papers come from, not yet registered

A venue entry is an index page plus a regular expression for the links on it that lead to paper
pages. Every paper page is read with ``eidothea.pagemeta`` (the ``citation_*`` tags publishers add for
Google Scholar), so PMLR, CVF, NeurIPS, ACL, RSS, OJS journals and most other sites need no code.
Pages are cached (``$EIDOTHEA_DATA/cache/pages``), so a rescan only fetches new papers. The built-in
registry is ``discover/venues.json``; ``add`` writes to ``$EIDOTHEA_DATA/venues.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path

from eidothea import http, pagemeta
from eidothea.discover.run import Progress, Tagger, store_record
from eidothea.paths import data_dir
from eidothea.store import Store

BUILTIN = Path(__file__).with_name("venues.json")
KNOWN = [  # host pattern -> (platform, how its paper links look)
    (r"proceedings\.mlr\.press", "pmlr", r"^https://proceedings\.mlr\.press/v\d+/[^/]+\.html$"),
    (r"openaccess\.thecvf\.com", "cvf", r"^https://openaccess\.thecvf\.com/content/[^/]+/html/[^/]+\.html$"),
    (r"papers\.nips\.cc|proceedings\.neurips\.cc", "neurips", r"/hash/[^/]+-Abstract[^/]*\.html$"),
    (r"aclanthology\.org", "acl", r"^https://aclanthology\.org/\d{4}\.[a-z-]+\.\d+/$"),
    (r"roboticsproceedings\.org", "rss", r"/rss\d+/p\d+\.html$"),
    (r"papers\.miccai\.org", "miccai", r"^https://papers\.miccai\.org/miccai-\d{4}/\d+-Paper\d+\.html$"),
    (r"openreview\.net", "openreview", ""),
    (r"arxiv\.org", "arxiv", ""),
]


def user_registry() -> Path:
    return data_dir() / "venues.json"


def registry() -> dict[str, dict]:
    entries = json.loads(BUILTIN.read_text())
    if user_registry().exists():
        entries += json.loads(user_registry().read_text())
    return {e["name"]: e for e in entries}


class _Links(HTMLParser):
    def __init__(self, base: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = base
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href and not href.startswith(("#", "mailto:", "javascript:")):
                self.links.append(urllib.parse.urljoin(self.base, href))


def links_of(html: str, base: str) -> list[str]:
    p = _Links(base)
    p.feed(html)
    return list(dict.fromkeys(u.split("#")[0] for u in p.links))


def page(url: str, *, cache: bool = True) -> dict:
    """``pagemeta.parse`` of one page, cached on disk."""
    path = data_dir() / "cache" / "pages" / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if cache and path.exists():
        return json.loads(path.read_text())
    resp = http.get(url, attempts=3, quiet=True)
    meta = pagemeta.parse(resp.text(), url) if resp.ok else {}
    if cache and resp.ok:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(meta))
    return meta


def paper_links(entry: dict) -> list[str]:
    resp = http.get(entry["url"], attempts=3, timeout=180)
    if not resp.ok:
        raise RuntimeError(f"index page answered http {resp.status}")
    rx = re.compile(entry["links"])
    return [u for u in links_of(resp.text(), entry["url"]) if rx.search(u)]


def scan_openalex(entry: dict, store: Store, *, max_papers: int, run: str) -> dict:
    """Every paper OpenAlex lists for one venue (``openalex_source``) and year: no scraping of the venue site."""
    from eidothea.discover.sources import OpenAlexSource

    oa, tagger = OpenAlexSource(), Tagger()
    filters = f"primary_location.source.id:{entry['openalex_source']}"
    if entry.get("year"):
        filters += f",publication_year:{entry['year']}"
    recs = oa.pages(filters, max_papers or 100000)
    h = {"records": len(recs), "kept": 0, "added": 0, "cost_usd": round(oa.cost, 4)}
    for rec in recs:
        kept, added = store_record(store, tagger, rec, f"venue:{entry['name']}", run, origin=f"venue/{entry['name']}")
        h["kept"] += kept
        h["added"] += added
    return h


def scan(entry: dict, store: Store, *, max_papers: int = 0, run: str = "", progress: Progress | None = None) -> dict:
    if entry.get("openalex_source"):
        return scan_openalex(entry, store, max_papers=max_papers, run=run)
    tagger = Tagger()
    links = paper_links(entry)
    if max_papers:
        links = links[:max_papers]
    h = {"links": len(links), "parsed": 0, "kept": 0, "added": 0, "empty": 0}
    source = f"venue:{entry['name']}"
    # a few pages in flight at once: overlaps response time, while eidothea.http keeps the host's pace
    with ThreadPoolExecutor(max_workers=4) as pool:
        metas = pool.map(page, links)
        for n, meta in enumerate(metas, 1):
            h = _store_page(entry, meta, store, tagger, source, run, h)
            if progress and (n % 20 == 0 or n == len(links)):
                progress.update(source, done=n, total=len(links), **h)
    return h


def _store_page(entry: dict, meta: dict, store: Store, tagger: Tagger, source: str, run: str, h: dict) -> dict:
    """Tag and store one paper page's metadata; count it in ``h``."""
    if not meta.get("title"):
        h["empty"] += 1
        return h
    meta.setdefault("venue", entry.get("venue", entry["name"]))
    meta.setdefault("year", entry.get("year"))
    h["parsed"] += 1
    kept, added = store_record(store, tagger, meta, source, run, origin=f"venue/{entry['name']}")
    h["kept"] += kept
    h["added"] += added
    return h


def sniff(url: str) -> dict:
    """What a site is and how to read it: a paper page, or an index whose links lead to paper pages."""
    platform, pattern = next(((p, rx) for host, p, rx in KNOWN if re.search(host, url)), ("", ""))
    resp = http.get(url, attempts=2)
    out = {"url": url, "status": resp.status, "platform": platform or "unknown"}
    if not resp.ok:
        return out
    meta = pagemeta.parse(resp.text(), url)
    if meta.get("title"):
        out.update(kind="paper page", meta={k: meta[k] for k in ("title", "venue", "year", "doi") if k in meta})
        return out
    links = links_of(resp.text(), url)
    host = urllib.parse.urlsplit(url).hostname
    if pattern:
        hits = [u for u in links if re.search(pattern, u)]
        out.update(kind="index", links=pattern, paper_links=len(hits), sample=hits[:3])
        return out
    shapes = Counter()
    examples: dict[str, str] = {}
    for u in links:
        if urllib.parse.urlsplit(u).hostname != host:
            continue
        shape = re.sub(r"[0-9a-f]{16,}", "HEX", urllib.parse.urlsplit(u).path)
        shape = re.sub(r"\d+", "N", shape)
        shape = re.sub(r"/[^/]+(\.html?)$", r"/SLUG\1", shape)
        shapes[shape] += 1
        examples.setdefault(shape, u)
    tried = []
    for shape, count in shapes.most_common(4):
        if count < 3:
            break
        m = page(examples[shape], cache=False)
        tried.append({"shape": shape, "links": count, "paper_page": bool(m.get("title"))})
        if m.get("title"):
            rx = "^" + re.escape(f"{urllib.parse.urlsplit(url).scheme}://{host}") + \
                re.escape(shape).replace("HEX", "[0-9a-f]+").replace("N", r"\d+").replace("SLUG", "[^/]+") + "$"
            out.update(kind="index", links=rx, paper_links=count, sample=[examples[shape]], tried=tried)
            return out
    out.update(kind="unknown", tried=tried,
               note="no link pattern led to pages with citation metadata; the listing may be rendered by JavaScript")
    return out


def candidates(store: Store, limit: int = 25) -> list[dict]:
    """Venues the store's probe-tagged papers come from that no registry entry covers, most papers first.
    Papers already read through a venue scan do not count."""
    known = " ".join(e.get("venue", "") + " " + e["name"] for e in registry().values()).lower()
    rows = store.db.execute(
        "SELECT p.venue, count(DISTINCT p.pid) n, max(p.doi) doi FROM papers p JOIN seen s ON s.pid=p.pid "
        "WHERE s.tag != '' AND p.venue != '' AND p.pid NOT IN (SELECT pid FROM seen WHERE source LIKE 'venue:%') "
        "GROUP BY p.venue ORDER BY n DESC").fetchall()
    out = []
    for r in rows:
        v = r["venue"]
        if re.search(r"(?i)arxiv|biorxiv|medrxiv|ssrn|research square|preprints?\b", v) or v.lower() in known:
            continue
        out.append({"venue": v, "papers": r["n"], "example_doi": r["doi"]})
        if len(out) >= limit:
            break
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea venues", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    s = sub.add_parser("scan")
    s.add_argument("names", nargs="+")
    s.add_argument("--max-papers", type=int, default=0)
    s.add_argument("--store", default=None)
    s.add_argument("--progress", default=None)
    sub.add_parser("sniff").add_argument("url")
    t = sub.add_parser("test")
    t.add_argument("name")
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("url")
    a.add_argument("--links", help="regex for paper links (default: what sniff finds)")
    a.add_argument("--venue", default="")
    a.add_argument("--year", type=int, default=None)
    o = sub.add_parser("add-openalex", help="a journal or conference by its OpenAlex record (no site scraping)")
    o.add_argument("name")
    o.add_argument("search", help="venue name to look up in OpenAlex")
    o.add_argument("--year", type=int, default=None)
    sub.add_parser("remove").add_argument("name")
    c = sub.add_parser("candidates")
    c.add_argument("--store", default=None)
    c.add_argument("--limit", type=int, default=25)
    args = ap.parse_args(argv)
    reg = registry()
    if args.cmd == "list":
        for e in reg.values():
            where = e.get("url") or f"openalex {e.get('openalex_source')}"
            print(f"  {e['name']:<16} {e.get('platform', ''):<9} {e.get('venue', '')}  {where}")
    elif args.cmd == "scan":
        store = Store(args.store)
        run = "venues-" + time.strftime("%Y%m%d-%H%M%S")
        progress = Progress(args.progress, run)
        unknown = [n for n in args.names if n not in reg]
        if unknown:
            print(f"unknown venues {unknown}; see `eidothea venues list`", file=sys.stderr)
            return 2

        def one(name: str) -> tuple[str, dict]:
            try:
                return name, scan(reg[name], store, max_papers=args.max_papers, run=run, progress=progress)
            except Exception as exc:  # noqa: BLE001
                return name, {"error": f"{exc.__class__.__name__}: {exc}"}

        health = {}
        # venues on different hosts scan at the same time; pages of one host keep that host's pace
        with ThreadPoolExecutor(max_workers=min(8, len(args.names))) as pool:
            for name, h in pool.map(one, args.names):
                health[name] = h
                print(f"{name}: {h}", flush=True)
        progress.finish(health=health, run_status="FAIL" if all("error" in h for h in health.values()) else "OK",
                        store=store.stats())
    elif args.cmd == "sniff":
        print(json.dumps(sniff(args.url), indent=1))
    elif args.cmd == "test":
        e = reg[args.name]
        if e.get("openalex_source"):
            print(json.dumps(scan_openalex(e, Store(":memory:"), max_papers=5, run="test")))
            return 0
        links = paper_links(e)
        print(f"{len(links)} paper links on the index")
        for u in links[:2]:
            m = page(u, cache=False)
            print(f"  {u}\n    -> {m.get('title', '(no citation metadata)')[:90]} | {m.get('year')} | "
                  f"abstract {len(m.get('abstract', ''))} chars")
    elif args.cmd == "add":
        links = args.links
        if not links:
            s = sniff(args.url)
            links = s.get("links")
            if not links:
                print(json.dumps(s, indent=1))
                print("no paper-link pattern found: pass --links", file=sys.stderr)
                return 1
        entries = json.loads(user_registry().read_text()) if user_registry().exists() else []
        entries = [x for x in entries if x["name"] != args.name]
        entries.append({"name": args.name, "url": args.url, "links": links, "venue": args.venue or args.name,
                        "year": args.year})
        user_registry().parent.mkdir(parents=True, exist_ok=True)
        user_registry().write_text(json.dumps(entries, indent=1))
        print(f"added {args.name}: {links}")
    elif args.cmd == "add-openalex":
        from eidothea.discover.sources import openalex_params
        q = urllib.parse.urlencode({**{k: v for k, v in openalex_params().items() if k != "select"},
                                    "search": args.search, "per-page": 5,
                                    "select": "id,display_name,works_count,type"})
        hits = json.loads(http.get(f"https://api.openalex.org/sources?{q}").body).get("results") or []
        if not hits:
            print(f"no OpenAlex venue matches {args.search!r}", file=sys.stderr)
            return 1
        for h in hits:
            print(f"  {h['id'].rsplit('/', 1)[-1]}  {h['works_count']:>7} works  {h['type']:<11} {h['display_name']}")
        best = hits[0]
        entries = json.loads(user_registry().read_text()) if user_registry().exists() else []
        entries = [x for x in entries if x["name"] != args.name]
        entries.append({"name": args.name, "venue": best["display_name"], "year": args.year, "platform": "openalex",
                        "openalex_source": best["id"].rsplit("/", 1)[-1]})
        user_registry().parent.mkdir(parents=True, exist_ok=True)
        user_registry().write_text(json.dumps(entries, indent=1))
        print(f"added {args.name}: {best['display_name']} ({args.year or 'all years'}); "
              "pick another id from the list by editing venues.json if the first is wrong")
    elif args.cmd == "remove":
        entries = json.loads(user_registry().read_text()) if user_registry().exists() else []
        kept = [x for x in entries if x["name"] != args.name]
        if len(kept) == len(entries):
            print(f"{args.name} is not in {user_registry()} (built-in venues cannot be removed)", file=sys.stderr)
            return 1
        user_registry().write_text(json.dumps(kept, indent=1))
    elif args.cmd == "candidates":
        for c in candidates(Store(args.store), args.limit):
            print(f"  {c['papers']:4d}  {c['venue']}  (e.g. {c['example_doi']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
