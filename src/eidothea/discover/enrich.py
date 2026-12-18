"""Fill in what the store's papers lack, and rank them by the attention they get.

    eidothea enrich --tag medical_robotics                  # abstracts, then models/datasets and repo stars
    eidothea enrich --tag robot_learning --only abstracts --limit 500
    eidothea trending --tag robot_learning --days 14        # most talked-about recent papers

``abstracts``: papers without an abstract (common for IEEE and Springer papers in OpenAlex) are looked
up in Semantic Scholar's batch API, then IEEE Xplore and Springer Nature when their keys are set
(``IEEE_API_KEY``, ``SPRINGER_API_KEY``). An abstract matters twice: probe tagging reads it, and so
do the evidence cards. Papers that gain one are tagged again.

``artifacts``: for arXiv papers, the Hugging Face models, datasets and Spaces that cite them
(``hf_models``, ``hf_datasets``, ``hf_downloads``, ``hf_likes`` signals). ``stars``: GitHub stars of the
code repositories the paper links (``github_stars``; ``GITHUB_TOKEN`` raises the rate limit).

``trending`` scores papers by those signals plus the feeds' (Hacker News points, Hugging Face
upvotes, Bluesky likes), log-scaled so one viral post does not drown everything else.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from eidothea import config, http
from eidothea.discover.more_sources import ieee_record, springer_record
from eidothea.discover.run import Tagger
from eidothea.discover.sources import s2_record
from eidothea.store import Store

WEIGHTS = {"hn_points": 1.0, "hf_upvotes": 1.0, "bsky_likes": 1.0, "github_stars": 0.7, "hf_downloads": 0.4,
           "hf_likes": 0.6, "hf_models": 0.5, "hf_datasets": 0.5, "cited_by": 0.5}


def _missing_abstract(store: Store, tag: str, limit: int) -> list[dict]:
    return [p for p in store.papers(tag=tag, order="cited", limit=0)
            if len(p.get("abstract") or "") < 80 and (p.get("doi") or p.get("arxiv"))][:limit or None]


def _s2_abstracts(papers: list[dict]) -> dict[int, dict]:
    ids = [f"ARXIV:{p['arxiv']}" if p.get("arxiv") else f"DOI:{p['doi']}" for p in papers]
    out = {}
    for i in range(0, len(ids), 500):
        try:
            rows = http.post_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=title,abstract,"
                                  "externalIds,year,venue,citationCount", {"ids": ids[i:i + 500]},
                                  headers=config.s2_headers(), attempts=4)
        except http.HttpError as e:
            print(f"  Semantic Scholar: {e} (set S2_API_KEY)", file=sys.stderr)
            break
        for p, r in zip(papers[i:i + 500], rows, strict=False):
            if r and r.get("abstract"):
                out[p["pid"]] = s2_record(r)
    return out


def _ieee_abstract(doi: str) -> dict | None:
    q = urllib.parse.urlencode({"apikey": config.get("IEEE_API_KEY"), "format": "json", "doi": doi})
    resp = http.get(f"https://ieeexploreapi.ieee.org/api/v1/search/articles?{q}", attempts=2, quiet=True)
    rows = resp.json().get("articles") if resp.ok else []
    return ieee_record(rows[0]) if rows else None


def _springer_abstract(doi: str) -> dict | None:
    q = urllib.parse.urlencode({"q": f"doi:{doi}", "api_key": config.get("SPRINGER_API_KEY")})
    resp = http.get(f"https://api.springernature.com/meta/v2/json?{q}", attempts=2, quiet=True)
    rows = resp.json().get("records") if resp.ok else []
    return springer_record(rows[0]) if rows else None


def abstracts(store: Store, tag: str = "", *, limit: int = 0) -> dict:
    """Fill missing abstracts; returns how many were found where."""
    todo = _missing_abstract(store, tag, limit)
    found = {pid: ("s2", rec) for pid, rec in _s2_abstracts(todo).items()}
    rest = [p for p in todo if p["pid"] not in found and p.get("doi")]
    for name, key, fn, prefix in (("ieee", "IEEE_API_KEY", _ieee_abstract, "10.1109/"),
                                  ("springer", "SPRINGER_API_KEY", _springer_abstract, "10.1007/")):
        if not config.has(key):
            continue
        for p in [p for p in rest if p["doi"].startswith(prefix) and p["pid"] not in found]:
            rec = fn(p["doi"])
            if rec and rec.get("abstract"):
                found[p["pid"]] = (name, rec)
    tagger, run = Tagger(), "enrich-" + time.strftime("%Y%m%d-%H%M%S")
    by: dict[str, int] = {}
    for pid, (name, rec) in found.items():
        p = store.get(pid)
        merged = {**{k: p.get(k) for k in ("title", "doi", "arxiv", "openalex")}, "abstract": rec["abstract"]}
        store.upsert(merged, f"enrich:{name}", "", run)
        for t in tagger.tags({**p, "abstract": rec["abstract"]}):
            store.tag(pid, f"enrich:{name}", t, run)
        by[name] = by.get(name, 0) + 1
    return {"missing": len(todo), "filled": len(found), "by_source": by}


def _hf_counts(arxiv_id: str) -> dict[str, float]:
    out = {"hf_models": 0.0, "hf_datasets": 0.0, "hf_downloads": 0.0, "hf_likes": 0.0}
    for kind in ("models", "datasets", "spaces"):
        resp = http.get(f"https://huggingface.co/api/{kind}?filter=arxiv:{arxiv_id}&limit=100", attempts=2,
                        quiet=True, cache=86400)
        rows = resp.json() if resp.ok else []
        if kind != "spaces":
            out[f"hf_{kind}"] = float(len(rows))
        out["hf_downloads"] += sum(r.get("downloads") or 0 for r in rows)
        out["hf_likes"] += sum(r.get("likes") or 0 for r in rows)
    return out


def artifacts(store: Store, tag: str = "", *, limit: int = 200) -> dict:
    """Hugging Face models, datasets and Spaces for the tag's arXiv papers, as signals."""
    papers = [p for p in store.papers(tag=tag, order="cited", limit=0) if p.get("arxiv")][:limit or None]
    with ThreadPoolExecutor(4) as pool:
        counts = list(pool.map(lambda p: _hf_counts(p["arxiv"]), papers))
    with_any = 0
    for p, c in zip(papers, counts, strict=True):
        url = f"https://huggingface.co/papers/{p['arxiv']}"
        for kind, value in c.items():
            if value:
                store.signal(p["pid"], kind, value, url)
        with_any += any(c.values())
    return {"papers": len(papers), "with_artifacts": with_any}


GITHUB_REPO = re.compile(r"https?://github\.com/([\w.-]+)/([\w.-]+)")


def stars(store: Store, tag: str = "", *, limit: int = 200) -> dict:
    """GitHub stars of the repositories the tag's papers link (their ``code`` field)."""
    headers = {"Accept": "application/vnd.github+json"}
    if config.has("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {config.get('GITHUB_TOKEN')}"
    pairs = []
    for p in store.papers(tag=tag, order="cited", limit=0):
        for url in p.get("code") or []:
            m = GITHUB_REPO.match(url)
            if m:
                pairs.append((p["pid"], m.group(1), m.group(2).removesuffix(".git")))
    pairs = pairs[:limit or None]
    done = blocked = 0
    for pid, owner, repo in pairs:
        resp = http.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers, attempts=2, quiet=True,
                        cache=86400)
        if resp.status == 403:
            blocked += 1
            if blocked >= 3:
                break
            continue
        if resp.ok:
            store.signal(pid, "github_stars", resp.json().get("stargazers_count") or 0,
                         f"https://github.com/{owner}/{repo}")
            done += 1
    return {"repos": len(pairs), "with_stars": done, "blocked": blocked}


def trending(store: Store, tag: str = "", *, days: int = 30, top: int = 30) -> list[dict]:
    """Recent papers (date within ``days``) ranked by their log-scaled attention signals."""
    since = time.strftime("%Y-%m-%d", time.localtime(time.time() - days * 86400))
    rows = store.db.execute("SELECT s.pid, s.kind, max(s.value) FROM signals s GROUP BY s.pid, s.kind").fetchall()
    per: dict[int, dict[str, float]] = {}
    for pid, kind, value in rows:
        per.setdefault(pid, {})[kind] = value
    tagged = {p["pid"] for p in store.papers(tag=tag)} if tag else None
    out = []
    for pid, sig in per.items():
        if tagged is not None and pid not in tagged:
            continue
        p = store.get(pid) or {}
        if str(p.get("date") or p.get("added") or "")[:10] < since:
            continue
        score = sum(WEIGHTS.get(k, 0.5) * math.log1p(v) for k, v in sig.items())
        out.append({"score": round(score, 2), "id": p.get("id"), "title": p.get("title"), "date": p.get("date"),
                    "signals": {k: int(v) for k, v in sig.items()}, "url": p.get("url")})
    return sorted(out, key=lambda r: -r["score"])[:top]


def main_enrich(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea enrich", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default="", help="only this set or set/probe (default: the whole store)")
    ap.add_argument("--only", nargs="*", choices=["abstracts", "artifacts", "stars"],
                    default=["abstracts", "artifacts", "stars"])
    ap.add_argument("--limit", type=int, default=200, help="most papers per step (0: all)")
    ap.add_argument("--store")
    args = ap.parse_args(argv)
    store = Store(args.store)
    report = {}
    if "abstracts" in args.only:
        report["abstracts"] = abstracts(store, args.tag, limit=args.limit)
    if "artifacts" in args.only:
        report["artifacts"] = artifacts(store, args.tag, limit=args.limit)
    if "stars" in args.only:
        report["stars"] = stars(store, args.tag, limit=args.limit)
    print(json.dumps(report, indent=1))
    return 0


def main_trending(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea trending", description="recent papers by attention: Hacker News, "
                                 "Hugging Face, Bluesky, GitHub stars (run feeds scan and enrich first)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--store")
    args = ap.parse_args(argv)
    rows = trending(Store(args.store), args.tag, days=args.days, top=args.top)
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    for r in rows:
        sig = " ".join(f"{k}={v}" for k, v in sorted(r["signals"].items()))
        print(f"  {r['score']:6.2f}  {(r['date'] or '')[:10]}  {r['title'][:80]}  [{r['id']}]  {sig}")
    return 0
