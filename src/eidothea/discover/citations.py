"""More ways from known papers to new ones: OpenCitations links and Semantic Scholar recommendations.

    eidothea recommend --set robot_learning                # papers like the set's 50 most cited
    eidothea recommend --ids 2303.04137 10.1109/cvpr.2016.90 --limit 300
    eidothea snowball --set robot_learning --via openalex opencitations

``snowball`` follows OpenAlex's citation graph by default; ``--via opencitations`` adds the open
citation index of OpenCitations (https://opencitations.net, CC0 data built from Crossref, PubMed and
others), which has links OpenAlex misses and needs no key. ``recommend`` asks Semantic Scholar's
recommendation model for papers similar to a set of seeds: it finds work that neither cites nor is
cited by them, which neither keywords nor snowballing reach. Recommended papers are kept when they
match a probe, or always with ``--keep-all``.
"""

from __future__ import annotations

import argparse
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from eidothea import config, http
from eidothea.discover.run import Tagger, store_record
from eidothea.discover.sources import S2_FIELDS, s2_record
from eidothea.store import Store, norm_doi

OC = "https://api.opencitations.net/index/v2"
S2_REC = "https://api.semanticscholar.org/recommendations/v1/papers/"


def _dois_in(field: str) -> list[str]:
    """DOIs in an OpenCitations id list such as ``omid:br/06 doi:10.1/x openalex:W1``."""
    return [norm_doi(t[4:]) for t in (field or "").split() if t.startswith("doi:")]


def opencitations(doi: str, direction: str = "references") -> list[str]:
    """DOIs that ``doi`` cites (``references``) or that cite it (``citations``)."""
    resp = http.get(f"{OC}/{direction}/doi:{urllib.parse.quote(doi, safe='/')}", attempts=3, quiet=True, timeout=60,
                    cache=86400)
    if not resp.ok:
        return []
    side = "cited" if direction == "references" else "citing"
    return [d for row in resp.json() for d in _dois_in(row.get(side, ""))[:1]]


def opencitations_links(dois: list[str], direction: str = "both", workers: int = 4,
                        max_links: int = 3000) -> dict[str, int]:
    """For each DOI linked to the seeds, how many seeds it is linked to: the ``max_links`` most linked
    (a famous seed can have tens of thousands of citing papers; the most shared ones matter most)."""
    dirs = ["references", "citations"] if direction == "both" else \
        ["references" if direction == "backward" else "citations"]
    jobs = [(d, k) for d in dois for k in dirs]
    links: dict[str, int] = {}
    with ThreadPoolExecutor(workers) as pool:
        for found in pool.map(lambda job: opencitations(*job), jobs):
            for d in set(found):
                links[d] = links.get(d, 0) + 1
    seeds = set(dois)
    ranked = sorted(((d, n) for d, n in links.items() if d not in seeds), key=lambda kv: -kv[1])
    return dict(ranked[:max_links])


def _s2_id(p: dict) -> str:
    if p.get("arxiv"):
        return f"ARXIV:{p['arxiv']}"
    if p.get("doi"):
        return f"DOI:{p['doi']}"
    return p.get("s2") or ""


def recommendations_for(seed_id: str, limit: int = 100) -> list[dict]:
    """Recommendations for one paper (``ARXIV:...``, ``DOI:...`` or an S2 id); a lighter endpoint."""
    resp = http.get(f"{S2_REC}forpaper/{urllib.parse.quote(seed_id, safe=':')}?limit={min(limit, 500)}"
                    f"&fields={S2_FIELDS}", headers=config.s2_headers(), attempts=4, quiet=True,
                    cache=86400)
    return [s2_record(p) for p in resp.json().get("recommendedPapers") or []] if resp.ok else []


def recommendations(seed_ids: list[str], *, negative: list[str] | None = None, limit: int = 500) -> list[dict]:
    """Semantic Scholar's recommendations for a list of seed papers (S2 ids, ``ARXIV:``, ``DOI:``).

    Without ``S2_API_KEY`` the shared pool often answers 429 to the batch call; then the first ten
    seeds are asked one by one instead."""
    try:
        return _recommend_batch(seed_ids, negative=negative, limit=limit)
    except http.HttpError as e:
        if e.status != 429:
            raise
        print("  Semantic Scholar is rate-limiting (set S2_API_KEY); asking seed by seed", file=sys.stderr)
        out: dict[str, dict] = {}
        for sid in seed_ids[:10]:
            for r in recommendations_for(sid, max(20, limit // 10)):
                out.setdefault(r.get("s2") or r["title"], r)
        return list(out.values())[:limit]


def _recommend_batch(seed_ids: list[str], *, negative: list[str] | None, limit: int) -> list[dict]:
    # the API takes Semantic Scholar paper ids, so seeds given another way are looked up first
    looked = http.post_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=paperId",
                            {"ids": seed_ids[:500]}, headers=config.s2_headers(), attempts=4)
    pos = [p["paperId"] for p in looked if p and p.get("paperId")]
    if not pos:
        return []
    neg = []
    if negative:
        looked = http.post_json("https://api.semanticscholar.org/graph/v1/paper/batch?fields=paperId",
                                {"ids": negative[:500]}, headers=config.s2_headers(), attempts=4)
        neg = [p["paperId"] for p in looked if p and p.get("paperId")]
    data = http.post_json(f"{S2_REC}?limit={min(limit, 500)}&fields={S2_FIELDS}",
                          {"positivePaperIds": pos, "negativePaperIds": neg}, headers=config.s2_headers(), attempts=4)
    return [s2_record(p) for p in data.get("recommendedPapers") or []]


def recommend(store: Store, *, set_name: str | None = None, tag: str | None = None, ids: list[str] | None = None,
              seeds: int = 50, limit: int = 500, keep_all: bool = False, run: str = "") -> dict:
    """Store Semantic Scholar's recommendations for seed papers; returns counts."""
    if ids:
        seed_rows = [{"arxiv": i} if "/" not in i and i[:1].isdigit() and "." in i and not i.startswith("10.")
                     else {"doi": norm_doi(i)} for i in ids]
    elif set_name or tag:
        seed_rows = store.papers(tag=tag or set_name, limit=seeds, order="cited")
    else:
        raise ValueError("pass set_name, tag or ids")
    seed_ids = [i for i in (_s2_id(p) for p in seed_rows) if i]
    recs = recommendations(seed_ids, limit=limit)
    tagger = Tagger()
    run = run or "recommend-" + time.strftime("%Y%m%d-%H%M%S")
    origin = f"{set_name or (tag or 'recommend').split('/')[0]}/_recommended"
    kept = added = 0
    for rec in recs:
        k, a = store_record(store, tagger, rec, "s2:recommend", run, origin=origin if keep_all else "",
                            require_match=not keep_all)
        kept += k
        added += a
    return {"seeds": len(seed_ids), "recommended": len(recs), "kept": kept, "added": added}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea recommend", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", help="seed from this set's most cited papers")
    ap.add_argument("--tag", help="seed from papers with this exact tag")
    ap.add_argument("--ids", nargs="*", help="seed papers by arXiv id or DOI")
    ap.add_argument("--seeds", type=int, default=50)
    ap.add_argument("--limit", type=int, default=500, help="most recommendations (the API's cap is 500)")
    ap.add_argument("--keep-all", action="store_true", help="keep recommendations that match no probe too")
    ap.add_argument("--store")
    args = ap.parse_args(argv)
    if not (args.set or args.tag or args.ids):
        ap.error("pass --set, --tag or --ids")
    h = recommend(Store(args.store), set_name=args.set, tag=args.tag, ids=args.ids, seeds=args.seeds,
                  limit=args.limit, keep_all=args.keep_all)
    print(f"{h['recommended']} recommended for {h['seeds']} seeds: {h['kept']} kept, {h['added']} new to the store")
    return 0


if __name__ == "__main__":
    sys.exit(main())
