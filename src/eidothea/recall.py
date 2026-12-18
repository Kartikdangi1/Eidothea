"""How many of the papers that matter does the store hold? Recall against a reference set.

    eidothea recall build robot_learning --survey 2405.07503 10.1109/TRO.2024.123   # reference lists of surveys
    eidothea recall add robot_learning --from-file must_read.bib                    # papers you know matter
    eidothea recall eval robot_learning --set robot_learning --since 2023

A reference set (``$EIDOTHEA_DATA/recall/<name>.jsonl``) is a list of papers the field's own experts
point to: the reference lists of recent surveys (fetched through OpenAlex, else Semantic Scholar),
plus anything you add. ``eval`` checks each against the store, by identifier or fuzzy title, and
reports

* **recall**: share of reference papers the store holds, and share it holds *and* tagged for the set
  (found by a probe of that set, or matching one);
* the same split by survey, by year and by kind of venue (preprint, conference, journal);
* which source found each hit, and how many hits **only** that source found (its unique value);
* the misses, so the next probe, venue or source can be chosen from evidence.

Every evaluation is appended to ``<name>.history.jsonl``, so recall can be tracked as sources are added.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path

from eidothea import http
from eidothea.discover.sources import OpenAlexSource
from eidothea.paths import data_dir
from eidothea.store import Store, clean_record, normalize_title, parse_id


def truth_path(name: str) -> Path:
    return data_dir() / "recall" / f"{name}.jsonl"


def load_truth(name: str) -> list[dict]:
    p = truth_path(name)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def key_of(r: dict) -> str:
    return (r.get("openalex") or r.get("doi") or r.get("arxiv") or normalize_title(r.get("title", ""))).lower()


def save_truth(name: str, rows: list[dict]) -> None:
    p = truth_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def merge_truth(name: str, new: list[dict], label: str) -> tuple[int, int]:
    rows = load_truth(name)
    index = {key_of(r): r for r in rows}
    added = 0
    for rec in new:
        r = clean_record(rec)
        if not r.get("title"):
            continue
        r = {k: r[k] for k in ("title", "year", "doi", "arxiv", "openalex", "venue", "type") if r.get(k)}
        k = key_of(r)
        if k in index:
            index[k].setdefault("from", [])
            if label not in index[k]["from"]:
                index[k]["from"].append(label)
            continue
        r.update({"from": [label], "added": time.strftime("%Y-%m-%d")})
        rows.append(r)
        index[k] = r
        added += 1
    save_truth(name, rows)
    return added, len(rows)


def survey_references(survey: str, oa: OpenAlexSource) -> tuple[str, list[dict]]:
    """(survey title, its references as records): OpenAlex first, Semantic Scholar if OpenAlex has none."""
    dois = [a.split(":", 1)[1] for a in parse_id(survey) if a.startswith("doi:")]
    dois += [f"10.48550/arxiv.{a.split(':', 1)[1].lower()}" for a in parse_id(survey) if a.startswith("arxiv:")]
    recs = oa.by_ids(dois, key="doi") if dois else []
    if recs and recs[0].get("refs"):
        return recs[0]["title"], oa.by_ids(recs[0]["refs"])
    ref = next((f"arXiv:{a.split(':', 1)[1]}" for a in parse_id(survey) if a.startswith("arxiv:")),
               next((f"DOI:{d}" for d in dois), survey))
    headers = {"x-api-key": os.environ["S2_API_KEY"]} if os.environ.get("S2_API_KEY") else {}
    url = (f"https://api.semanticscholar.org/graph/v1/paper/{urllib.parse.quote(ref)}/references?"
           "fields=title,year,externalIds,venue&limit=1000")
    resp = http.get(url, headers=headers, attempts=4)
    if not resp.ok:
        return (recs[0]["title"] if recs else survey), []
    out = []
    for item in json.loads(resp.body).get("data") or []:
        p = item.get("citedPaper") or {}
        ext = p.get("externalIds") or {}
        out.append({"title": p.get("title") or "", "year": p.get("year"), "doi": ext.get("DOI") or "",
                    "arxiv": ext.get("ArXiv") or "", "venue": p.get("venue") or ""})
    return (recs[0]["title"] if recs else survey), out


def venue_kind(r: dict) -> str:
    v = (r.get("venue") or "").lower()
    if not v or re.search(r"arxiv|biorxiv|medrxiv|preprint|ssrn|research square", v) or r.get("type") == "preprint":
        return "preprint or unknown"
    if re.search(r"conference|proceedings|symposium|workshop|neurips|neural information|icml|iclr|cvpr|iccv|eccv|"
                 r"corl|robot learning|rss|science and systems|icra|iros|aaai|ijcai|acl|emnlp|naacl", v):
        return "conference"
    return "journal"


def evaluate(name: str, store: Store, *, set_name: str = "", since: int = 0, until: int = 0) -> dict:
    truth = [t for t in load_truth(name) if t.get("status", "open") == "open"
             and (not since or (t.get("year") or 0) >= since) and (not until or (t.get("year") or 9999) <= until)]
    found, tagged = 0, 0
    by = {k: defaultdict(lambda: [0, 0]) for k in ("survey", "year", "venue_kind")}
    sources_hit: Counter[str] = Counter()
    unique: Counter[str] = Counter()
    misses = []
    for t in truth:
        pid = store.find(clean_record(t))
        hit = pid is not None
        is_tagged = False
        if hit:
            tags = store.tags(pid)
            is_tagged = not set_name or any(x.startswith(f"{set_name}/") for x in tags)
            srcs = {s["source"].split(":")[0] for s in store.sightings(pid)}
            sources_hit.update(srcs)
            if len(srcs) == 1:
                unique[next(iter(srcs))] += 1
        found += hit
        tagged += hit and is_tagged
        year = str(t.get("year") or "unknown")
        for k, v in (("year", year), ("venue_kind", venue_kind(t))):
            by[k][v][0] += 1
            by[k][v][1] += hit
        for s in t.get("from") or ["(none)"]:
            by["survey"][s][0] += 1
            by["survey"][s][1] += hit
        if not hit:
            misses.append({k: t.get(k) for k in ("title", "year", "venue", "doi", "arxiv") if t.get(k)})
    n = len(truth)

    def table(d):
        return {k: {"total": a, "found": b, "recall": round(b / a, 3) if a else None}
                for k, (a, b) in sorted(d.items(), key=lambda kv: -kv[1][0])}

    return {"name": name, "date": time.strftime("%Y-%m-%d"), "reference_papers": n, "found": found,
            "recall": round(found / n, 3) if n else None,
            "found_and_tagged": tagged, "recall_tagged": round(tagged / n, 3) if n and set_name else None,
            "set": set_name, "since": since or None, "by_survey": table(by["survey"]), "by_year": table(by["year"]),
            "by_venue_kind": table(by["venue_kind"]), "found_by_source": dict(sources_hit.most_common()),
            "only_found_by": dict(unique.most_common()), "misses": misses[:50], "missed": len(misses)}


def report(r: dict) -> str:
    pct = lambda x: f"{x * 100:.1f}%" if x is not None else "n/a"   # noqa: E731
    lines = [f"recall {r['name']}: {pct(r['recall'])} ({r['found']} of {r['reference_papers']} reference papers in the store)"]
    if r["set"]:
        lines.append(f"  found and tagged for {r['set']}: {pct(r['recall_tagged'])} ({r['found_and_tagged']})")
    for key, label in (("by_venue_kind", "by kind of venue"), ("by_year", "by year"), ("by_survey", "by survey")):
        lines.append(f"  {label}:")
        for k, v in list(r[key].items())[:12]:
            lines.append(f"    {k[:60]:<60} {v['found']:>4}/{v['total']:<4} {pct(v['recall'])}")
    lines.append("  found by source (papers each source contributed; only = no other source found it):")
    for s, n in r["found_by_source"].items():
        lines.append(f"    {s:<12} {n:>5}   only {r['only_found_by'].get(s, 0)}")
    lines.append(f"  missed {r['missed']}; first ones:")
    for m in r["misses"][:12]:
        lines.append(f"    - {m.get('title', '')[:80]} ({m.get('year', '?')}, {m.get('venue', '') or 'no venue'})")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea recall", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="add the reference lists of surveys to a reference set")
    b.add_argument("name")
    b.add_argument("--survey", nargs="+", required=True, help="arXiv ids or DOIs of survey papers")
    b.add_argument("--min-year", type=int, default=0, help="skip references older than this")
    a = sub.add_parser("add", help="add papers by id or from a BibTeX/RIS/CSV file")
    a.add_argument("name")
    a.add_argument("ids", nargs="*")
    a.add_argument("--from-file")
    e = sub.add_parser("eval")
    e.add_argument("name")
    e.add_argument("--set", default="", help="also report recall among papers tagged for this probe set")
    e.add_argument("--since", type=int, default=0, help="only reference papers from this year on")
    e.add_argument("--until", type=int, default=0)
    e.add_argument("--store", default=None)
    e.add_argument("--json", action="store_true")
    sub.add_parser("list")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        oa = OpenAlexSource()
        for s in args.survey:
            title, refs = survey_references(s, oa)
            refs = [r for r in refs if not args.min_year or (r.get("year") or 0) >= args.min_year]
            added, total = merge_truth(args.name, refs, f"survey:{s}")
            print(f"  {s} ({title[:70]}): {len(refs)} references, {added} new; reference set now {total}")
    elif args.cmd == "add":
        from eidothea.discover.ingest import parse_refs, resolve
        recs = parse_refs(Path(args.from_file)) if args.from_file else []
        recs += [r for r in (resolve(i) for i in args.ids) if r.get("title")]
        added, total = merge_truth(args.name, recs, "manual")
        print(f"{added} added; reference set {args.name} now {total}")
    elif args.cmd == "eval":
        r = evaluate(args.name, Store(args.store), set_name=args.set, since=args.since, until=args.until)
        hist = truth_path(args.name).with_suffix(".history.jsonl")
        hist.parent.mkdir(parents=True, exist_ok=True)
        with hist.open("a") as f:
            f.write(json.dumps({k: r[k] for k in ("date", "reference_papers", "found", "recall", "recall_tagged",
                                                  "set", "since", "found_by_source")}) + "\n")
        print(json.dumps(r, indent=1) if args.json else report(r))
    elif args.cmd == "list":
        for p in sorted((data_dir() / "recall").glob("*.jsonl")):
            if not p.name.endswith(".history.jsonl"):
                print(f"  {p.stem:<24} {sum(1 for _ in p.open())} reference papers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
