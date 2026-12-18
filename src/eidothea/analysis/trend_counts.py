"""Share of scanned papers per trend, first six months of a scan against the last six.

    eidothea scan-arxiv-recent --set robot_learning --out data/scans/robot_learning
    eidothea trend-counts data/scans/robot_learning

Dedupes papers across probes, matches each trend regex (the set's ``TRENDS``, else its ``THEMES``)
against title + abstract, and prints the share of papers matching in the first and last six months.
Rough by construction: the probes decide which papers are in the pool, the early window can be small,
the regexes are keywords, and a share can fall just because other topics grew faster.
"""

from __future__ import annotations

import argparse
import collections
import re
import sys

from eidothea import scans
from eidothea.probes import sets


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea trend-counts", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scan_dir")
    ap.add_argument("--set", default=None, help="probe set whose TRENDS to use (default: the scan's own)")
    ap.add_argument("--months", type=int, default=6, help="length of the first and last window")
    args = ap.parse_args(argv)
    meta, _counts, papers = scans.load(args.scan_dir)
    name = args.set or meta.get("set")
    if not name:
        ap.error("the scan has no meta.json; pass --set")
    trends = sets.trends(sets.load(name))
    total: collections.Counter[str] = collections.Counter()
    hits: collections.defaultdict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
    for p in papers.values():
        month = p["created"][:7]
        total[month] += 1
        text = (p["title"] + " " + p["abstract"]).lower()
        for label, rx in trends.items():
            if re.search(rx, text):
                hits[label][month] += 1
    months = sorted(total)
    if len(months) < 2 * args.months:
        print(f"only {len(months)} months of papers; need {2 * args.months}", file=sys.stderr)
        return 1
    first, last = months[:args.months], months[-args.months:]
    n_first, n_last = (sum(total[m] for m in w) for w in (first, last))
    print(f"{len(papers)} unique papers, {months[0]} to {months[-1]}; "
          f"first {args.months} months n={n_first}, last {args.months} n={n_last}")
    rows = []
    for label in trends:
        a = sum(hits[label][m] for m in first) / n_first * 100
        b = sum(hits[label][m] for m in last) / n_last * 100
        rows.append((b / a if a else (float("inf") if b else 0.0), label, a, b, sum(hits[label][m] for m in last)))
    width = max(map(len, trends))
    for ratio, label, a, b, n in sorted(rows, reverse=True):
        print(f"{label:{width}s} {a:5.1f}% -> {b:5.1f}%  x{ratio:.1f}  (n last = {n})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
