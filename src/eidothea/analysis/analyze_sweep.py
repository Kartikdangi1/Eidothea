"""Tag, count and rank a full arXiv harvest (robotics by default; ``--taxonomy`` selects another field).

    eidothea harvest-arxiv-oai --set cs:cs:RO --from 2024-10-01 --out data/harvest/cs_RO
    eidothea analyze-sweep data/harvest/cs_RO/records.jsonl.gz --since 2024-10-01 --out data/sweeps/robotics

Reads one or more ``records.jsonl.gz`` files (from ``harvest-arxiv-oai``, ``harvest-biorxiv`` or
``scan-arxiv-monthly``), keeps papers created on or after ``--since`` (default: 24 months ago), tags
each with a subfield taxonomy (``--taxonomy``, default ``robotics``), and writes

* ``catalog.tsv.gz``: every paper (id, created, categories, tags, salience, venue, code, title);
* ``summary.json``: per-subfield counts and growth, monthly totals, category cross-lists, venues;
* ``top/<subfield>.jsonl``: the highest-salience papers per subfield, with abstracts, for reading.

Salience is a crude reading-priority score (accepted at a top venue, code or project page, a prize
or oral, many authors, a journal reference). It is not quality: new papers have no venue yet.

Other fields: ``--taxonomy neuro --primary q-bio.NC`` runs the same analysis on a neuroscience
harvest, ``--taxonomy humanoid`` or ``actuator`` on robotics again with finer subfields.
``--taxonomy`` is a built-in name (``eidothea.taxonomy``) or a module path with ``SUBFIELDS``, ``tag``
and ``tag_title``; ``--primary`` is the category whose primary-listed papers are ranked first in
each subfield's reading list.

Also writes ``abstracts.jsonl.gz``: one full record per paper (authors up to six, comments, journal
reference, DOI, abstract), so the catalog can be re-tagged or mapped (``body-map``, ``robot-map``,
``actuator-map``) without harvesting again.
"""

from __future__ import annotations

import argparse
import collections
import gzip
from eidothea.taxonomy import load as load_taxonomy
import json
import multiprocessing as mp
import re
import sys
from pathlib import Path

from eidothea import dates

from eidothea.taxonomy.robotics_taxonomy import SUBFIELDS, tag, tag_title  # noqa: E402

TOP_VENUE = re.compile(
    r"\b(corl|rss|icra|iros|humanoids|cvpr|iccv|eccv|neurips|nips|iclr|icml|aaai|ijcai|siggraph|"
    r"ra-l|t-ro|tro\b|ijrr|science robotics|nature|science\b|tpami|tmlr|jmlr|t-ase|tase|mechatronics|"  # noqa: E501
    r"ieee transactions|neuron|elife|plos|pnas|neuroimage|neuroscience|cerebral cortex|"
    r"neural computation|cosyne|cogsci|cell reports|current biology)\b", re.I)
PRIZE = re.compile(r"best (paper|student|systems|demo)|award|oral|spotlight|finalist", re.I)
PROJECT = re.compile(r"project page|github\.io|website|homepage", re.I)
ACCEPT = re.compile(r"accepted|to appear|published in|camera[- ]ready|proceedings", re.I)


def salience(r: dict) -> int:
    meta = f"{r['comments']} {r['journal_ref']}"
    s = 0
    if TOP_VENUE.search(meta) and (ACCEPT.search(meta) or r["journal_ref"]):
        s += 3
    if r["code"]:
        s += 2
    if PROJECT.search(meta):
        s += 1
    if PRIZE.search(meta):
        s += 2
    if r["n_authors"] >= 8:
        s += 1
    if r["journal_ref"]:
        s += 1
    return s


def _load_taxonomy(name: str) -> None:
    """Swap the module-level taxonomy before the worker pool forks (workers inherit it)."""
    global SUBFIELDS, tag, tag_title
    mod = load_taxonomy(name)
    SUBFIELDS, tag, tag_title = mod.SUBFIELDS, mod.tag, mod.tag_title


def _tag_pair(pair: tuple[str, str]) -> list[str]:
    return tag(*pair)


def venue(r: dict) -> str:
    m = TOP_VENUE.search(f"{r['comments']} {r['journal_ref']}")
    return m.group(1).lower() if m else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("records", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--since", default=dates.months_ago(24) + "-01", help="YYYY-MM-DD (default: 24 months ago)")
    ap.add_argument("--top", type=int, default=80)
    ap.add_argument("--taxonomy", default="robotics_taxonomy")
    ap.add_argument("--primary", default="cs.RO")
    ap.add_argument("--drop-untagged-primary", nargs="*", default=[],
                    help="drop papers with no subfield tag whose primary category is listed "
                         "(a harvested category that is only partly in scope, e.g. cs.NE)")
    args = ap.parse_args()
    _load_taxonomy(args.taxonomy)
    out = Path(args.out)
    (out / "top").mkdir(parents=True, exist_ok=True)

    papers: dict[str, dict] = {}
    skipped_old = 0
    since_ym = int(args.since[2:4]) * 100 + int(args.since[5:7])
    for path in args.records:
        with gzip.open(path, "rt") as f:
            for line in f:
                r = json.loads(line)
                # arXiv ids are YYMM.NNNNN; bioRxiv DOIs are 10.NNNN/YYYY.MM.DD.NNNNNN
                m = (re.match(r"(\d{2})(\d{2})\.\d+$", r["id"])
                     or re.match(r"10\.\d+/\d\d(\d{2})\.(\d{2})\.\d{2}\.", r["id"]))
                # The arXiv id carries the true first-submission month; the OAI "created" field can
                # be later for older papers (re-listed or newly cross-listed), so filter and bucket
                # by the id, and keep the OAI date only for reference.
                if not m or int(m.group(1)) * 100 + int(m.group(2)) < since_ym:
                    skipped_old += r["created"] >= args.since
                    continue
                r["oai_created"] = r["created"]
                r["created"] = f"20{m.group(1)}-{m.group(2)}-01"
                papers[r["id"]] = r
    print(f"{len(papers)} papers first submitted since {args.since} "
          f"({skipped_old} older papers re-listed in the window were dropped)")

    by_month: collections.Counter[str] = collections.Counter()
    cats: collections.Counter[str] = collections.Counter()
    venues: collections.Counter[str] = collections.Counter()
    tag_month: dict[str, collections.Counter] = {i: collections.Counter() for i, *_ in SUBFIELDS}
    tag_papers: dict[str, list[dict]] = {i: [] for i, *_ in SUBFIELDS}
    untagged = 0
    plist = list(papers.values())
    with mp.Pool(max(1, mp.cpu_count())) as pool:
        all_tags = pool.map(_tag_pair, [(r["title"], r["abstract"]) for r in plist], chunksize=200)
    if args.drop_untagged_primary:
        keep = [i for i, (r, tg) in enumerate(zip(plist, all_tags, strict=True))
                if tg or r["categories"].split()[0] not in args.drop_untagged_primary]
        print(f"dropped {len(plist) - len(keep)} untagged papers with primary category in "
              f"{args.drop_untagged_primary} (out of scope)")
        plist, all_tags = [plist[i] for i in keep], [all_tags[i] for i in keep]
        papers = {r["id"]: r for r in plist}
    with gzip.open(out / "catalog.tsv.gz", "wt") as cat:
        cat.write("id\tcreated\tcategories\ttags\tsalience\tvenue\tcode\ttitle\n")
        for r, tags in zip(plist, all_tags, strict=True):
            r["tags"], r["salience"] = tags, salience(r)
            month = r["created"][:7]
            by_month[month] += 1
            for c in r["categories"].split():
                cats[c] += 1
            v = venue(r)
            if v:
                venues[v] += 1
            if not tags:
                untagged += 1
            for t in tags:
                tag_month[t][month] += 1
                tag_papers[t].append(r)
            cat.write("\t".join([r["id"], r["created"], r["categories"], ",".join(tags),
                                 str(r["salience"]), v, "1" if r["code"] else "",
                                 r["title"].replace("\t", " ")]) + "\n")

    months = sorted(by_month)
    first12, last12 = months[:12], months[-12:]
    first6, last6 = months[-12:-6], months[-6:]
    summary = {"n_papers": len(papers), "since": args.since, "untagged": untagged,
               "months": {m: by_month[m] for m in months},
               "categories": dict(cats.most_common(40)), "venues": dict(venues.most_common(30)),
               "subfields": {}}
    n = lambda ms: sum(by_month[m] for m in ms)  # noqa: E731
    for sid, group, label, _rx in SUBFIELDS:
        tm = tag_month[sid]
        a, b = sum(tm[m] for m in first12), sum(tm[m] for m in last12)
        c, d = sum(tm[m] for m in first6), sum(tm[m] for m in last6)
        summary["subfields"][sid] = {
            "group": group, "label": label, "count": len(tag_papers[sid]),
            "share_first12": a / max(n(first12), 1), "share_last12": b / max(n(last12), 1),
            "share_prev6": c / max(n(first6), 1), "share_last6": d / max(n(last6), 1),
            "with_code": sum(1 for p in tag_papers[sid] if p["code"]),
        }
        # title matches first (the topic is in the title), then reading priority, then recency
        # primary-category papers first (other categories enter through incidental keyword
        # mentions), then a title match, then reading priority, then recency
        top = sorted(tag_papers[sid], key=lambda p: (p["categories"].split()[0] == args.primary,
                                                     sid in tag_title(p["title"]), p["salience"],
                                                     p["created"]), reverse=True)
        with open(out / "top" / f"{sid}.jsonl", "w") as f:
            for p in top[:args.top]:
                f.write(json.dumps({k: p[k] for k in ("id", "created", "title", "categories",
                                                      "comments", "journal_ref", "salience",
                                                      "code", "abstract", "tags")}) + "\n")
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    with gzip.open(out / "abstracts.jsonl.gz", "wt") as f:
        for r in plist:
            f.write(json.dumps({"id": r["id"], "month": r["created"][:7],
                                "categories": r["categories"], "title": r["title"],
                                "authors": r["authors"], "n_authors": r["n_authors"],
                                "comments": r["comments"], "journal_ref": r["journal_ref"],
                                "doi": r["doi"], "abstract": r["abstract"]}) + "\n")
    print(f"untagged: {untagged} ({untagged / max(len(papers), 1):.1%})")
    print(f"{'subfield':52s} {'n':>6s} {'first12':>8s} {'last12':>8s} {'x':>5s} {'prev6':>7s} "
          f"{'last6':>7s}")
    rows = sorted(summary["subfields"].items(), key=lambda kv: -kv[1]["count"])
    for _sid, s in rows:
        g = s["share_last12"] / s["share_first12"] if s["share_first12"] else float("inf")
        print(f"{s['label'][:52]:52s} {s['count']:6d} {s['share_first12']:8.1%} "
              f"{s['share_last12']:8.1%} {g:5.1f} {s['share_prev6']:7.1%} {s['share_last6']:7.1%}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
