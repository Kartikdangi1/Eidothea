"""Look into the paper store, and hand its papers to the rest of the pipeline.

    eidothea store stats
    eidothea store search "action chunking" --tag robot_learning --limit 20
    eidothea store show 2507.07969
    eidothea store export --tag robot_learning --out data/scans/robot_learning_store
    eidothea build-catalog data/scans/robot_learning_store          # catalogs, tables, growth
    eidothea fetch-fulltext --store --tag robot_learning --limit 200 # full texts of the store's papers

``export`` writes the scan layout (``eidothea.scans``): one ``<probe>.jsonl`` per probe of the set, so
``build-catalog``, ``trend-counts``, ``scan-to-sweep`` and ``download-pdfs`` work on store papers.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eidothea import scans
from eidothea.store import Store


def scan_record(p: dict) -> dict:
    return {"id": p["id"], "created": p.get("date") or (f"{p['year']}-01-01" if p.get("year") else ""),
            "title": p.get("title", ""), "abstract": p.get("abstract") or "", "categories": p.get("categories") or "",
            "authors": p.get("authors") or [], "doi": p.get("doi") or "", "venue": p.get("venue") or "",
            "code": p.get("code") or [], "cited_by": p.get("cited_by")}


def export(store: Store, tag: str, out: Path) -> dict:
    """The papers of one set (``tag``) in the scan layout; returns ``{probe: count}``."""
    out.mkdir(parents=True, exist_ok=True)
    scans.write_meta(out, {"set": tag, "kind": "store"})
    groups: dict[str, list[dict]] = {}
    for row in store.db.execute("SELECT pid, tag FROM seen WHERE tag LIKE ? GROUP BY pid, tag", (f"{tag}/%",)):
        probe = row["tag"].split("/", 1)[1]
        if probe.startswith("_"):
            continue
        groups.setdefault(probe, []).append(store.get(row["pid"]))
    for probe, papers in groups.items():
        (out / f"{probe}.jsonl").write_text("".join(json.dumps(scan_record(p)) + "\n" for p in papers))
    return {k: len(v) for k, v in groups.items()}


def brief(p: dict) -> str:
    return (f"{p['id']:<28} {p.get('year') or '':<5} {str(p.get('cited_by') or 0):>6}  "
            f"{(p.get('title') or '')[:80]}  [{(p.get('venue') or '')[:30]}]")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea store", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats")
    s = sub.add_parser("search")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--tag", default="")
    s.add_argument("--source", default="")
    s.add_argument("--from-year", type=int, default=0)
    s.add_argument("--to-year", type=int, default=0)
    s.add_argument("--order", choices=["cited", "new", "added"], default="cited")
    s.add_argument("--limit", type=int, default=25)
    sub.add_parser("show").add_argument("id")
    e = sub.add_parser("export")
    e.add_argument("--tag", required=True, help="probe set name")
    e.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    store = Store(args.store)
    if args.cmd == "stats":
        print(json.dumps(store.stats(), indent=1))
    elif args.cmd == "search":
        rows = store.papers(query=args.query, tag=args.tag, source=args.source, year_from=args.from_year,
                            year_to=args.to_year, order=args.order, limit=args.limit)
        print(f"{'id':<28} {'year':<5} {'cites':>6}  title  [venue]")
        for p in rows:
            print(brief(p))
    elif args.cmd == "show":
        pid = store.resolve(args.id)
        if pid is None:
            print(f"not in the store: {args.id}", file=sys.stderr)
            return 1
        p = store.get(pid)
        p["tags"], p["seen"] = store.tags(pid), store.sightings(pid)
        print(json.dumps(p, indent=1, ensure_ascii=False))
    elif args.cmd == "export":
        counts = export(store, args.tag, Path(args.out))
        print(f"{sum(counts.values())} paper-probe pairs in {len(counts)} probes -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
