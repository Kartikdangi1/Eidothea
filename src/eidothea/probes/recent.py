"""Every new arXiv paper for each probe of a set, newest first, kept up to date across runs.

    eidothea scan-arxiv-recent --set robot_learning --out data/scans/robot_learning
    eidothea scan-arxiv-recent --set robot_learning --out data/scans/robot_learning   # later: only what is new
    eidothea build-catalog data/scans/robot_learning

Pages through each probe sorted by submission date, newest first, back to ``--days`` ago, and appends
new papers to ``<out>/<probe>.jsonl`` (the scan layout of ``eidothea.scans``). A rerun stops paging a
probe at the first paper it already has, so updates are cheap. ``<out>/new.md`` lists the papers added
by the last run, with any code link found in the abstract or comments (a missing link only means the
authors did not put one in the arXiv metadata).
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

from eidothea import arxiv, scans
from eidothea.probes import sets


def scan_probe(query: str, since: str, seen: set[str], page_size: int, max_pages: int) -> list[dict]:
    new: list[dict] = []
    for page in range(max_pages):
        rows, total = arxiv.search(f"({query}) AND submittedDate:[{since} TO 999912312359]",
                                   start=page * page_size, max_results=page_size,
                                   sort_by="submittedDate", sort_order="descending")
        for r in rows:
            if r["id"] in seen:
                return new
            new.append(r)
            seen.add(r["id"])
        if len(rows) < page_size or (page + 1) * page_size >= total:
            return new
    print(f"  page cap reached ({max_pages} x {page_size}); older papers were not fetched")
    return new


def report(new: dict[str, list[dict]], days: int) -> str:
    md = [f"# New papers by probe (last {days} days, added by this run)", "",
          "A code link is a URL found in the arXiv abstract or comments; no link does not mean no code.", ""]
    for name, rows in new.items():
        md += [f"## {name}: {len(rows)} new", ""]
        rows = sorted(sorted(rows, key=lambda r: r["created"], reverse=True), key=lambda r: not r["code"])
        for r in rows:
            link = f" — {', '.join(r['code'])}" if r["code"] else ""
            md.append(f"- {r['title']} ({r['created']}, [{r['id']}](https://arxiv.org/abs/{r['id']})){link}")
        md.append("")
    return "\n".join(md)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea scan-arxiv-recent", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, help=f"probe set: {', '.join(sets.BUILTIN)} or a module path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--days", type=int, default=730, help="how far back the first run goes")
    ap.add_argument("--page-size", type=int, default=1000, help="results per request (arXiv allows up to 2000)")
    ap.add_argument("--max-pages", type=int, default=50, help="safety cap on pages per probe")
    ap.add_argument("--only", nargs="*", default=None, help="run only these probes")
    args = ap.parse_args(argv)
    probe_set = sets.load(args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    scans.write_meta(out, {"set": args.set, "kind": "recent"})
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=args.days)).strftime("%Y%m%d%H%M")
    new: dict[str, list[dict]] = {}
    for name, q in probe_set.PROBES.items():
        if args.only and name not in args.only:
            continue
        path = out / f"{name}.jsonl"
        seen = {r["id"] for r in scans.read_jsonl(path)}
        rows = scan_probe(q, since, seen, args.page_size, args.max_pages)
        with path.open("a") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        new[name] = rows
        print(f"{name}: {len(rows)} new, {len(seen)} in total", flush=True)
    (out / "new.md").write_text(report(new, args.days) + "\n")
    print(f"wrote {out / 'new.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
