"""Render the number tables of a landscape document from sweep outputs.

    eidothea build-landscape-tables data/sweeps/robotics \
        --citations data/cites/citations.tsv --topics data/scans/ml_transfer/counts.json \
        > data/landscape_tables.md

Reads ``summary.json`` and ``catalog.tsv.gz`` from ``analyze-sweep``, optional Semantic Scholar
citation counts (``fetch-citations``) and optional topic-probe counts (``scan-arxiv-topics``), and
prints markdown: volume by quarter, one row per subfield, the most
cited recent papers per subfield, and the probe counts. Numbers only, no interpretation.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from pathlib import Path

from eidothea.taxonomy import load as load_taxonomy
from eidothea.taxonomy.robotics_taxonomy import (  # noqa: E402, F401  (defaults; main() may swap them)
    SUBFIELDS,
    tag_title,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("analysis")
    ap.add_argument("--citations", default=None)
    ap.add_argument("--topics", default=None)
    ap.add_argument("--max-month", default=None, help="YYYY-MM: newest paper month eligible for citation ranking (default: all)")  # noqa: E501
    ap.add_argument("--per-field", type=int, default=4)
    ap.add_argument("--taxonomy", default="robotics_taxonomy", help="module with SUBFIELDS and tag_title")  # noqa: E501
    ap.add_argument("--primary", default="cs.RO", help="primary category named in the citation heading")  # noqa: E501
    args = ap.parse_args()
    global SUBFIELDS, tag_title
    mod = load_taxonomy(args.taxonomy)
    SUBFIELDS, tag_title = mod.SUBFIELDS, mod.tag_title
    root = Path(args.analysis)
    s = json.loads((root / "summary.json").read_text())
    out: list[str] = []

    months = s["months"]
    quarters: dict[str, int] = {}
    for m, n in months.items():
        y, mo = m.split("-")
        quarters[f"{y} Q{(int(mo) - 1) // 3 + 1}"] = quarters.get(f"{y} Q{(int(mo) - 1) // 3 + 1}", 0) + n  # noqa: E501
    out += ["| quarter | papers |", "|---|---|"] + [f"| {q} | {n:,} |" for q, n in quarters.items()]
    out += ["", f"Total {s['n_papers']:,} papers first submitted since {s['since']}; "
            f"{s['untagged']:,} ({s['untagged'] / s['n_papers']:.1%}) match no subfield.", ""]

    out += ["| group | subfield | papers | share first 12 mo | share last 12 mo | change | with code |",  # noqa: E501
            "|---|---|---|---|---|---|---|"]
    for sid, g, label, _ in SUBFIELDS:
        f = s["subfields"][sid]
        ch = f["share_last12"] / f["share_first12"] if f["share_first12"] else float("inf")
        out.append(f"| {g} | {label} | {f['count']:,} | {f['share_first12']:.1%} | "
                   f"{f['share_last12']:.1%} | x{ch:.1f} | {f['with_code']:,} |")
    out.append("")

    if args.citations and Path(args.citations).exists():
        cites = {}
        with open(args.citations) as fh:
            for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
                cites[r["id"]] = (int(r["citations"]), int(r["influential"]))
        tags, meta = {}, {}
        with gzip.open(root / "catalog.tsv.gz", "rt") as fh:
            for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
                tags[r["id"]] = set(r["tags"].split(",")) if r["tags"] else set()
                meta[r["id"]] = r
        out += [f"Most cited papers per subfield (Semantic Scholar counts; {args.primary} primary, title matches the "  # noqa: E501
                f"subfield, first submitted up to {args.max_month or 'now'}; counts of recent papers are small):", ""]  # noqa: E501
        for sid, _g, label, _ in SUBFIELDS:
            rows = []
            for pid, (c, inf) in cites.items():
                m = meta.get(pid)
                if not m or sid not in tags[pid] or (args.max_month and pid[:2] + "-" + pid[2:4] > args.max_month[2:]):
                    continue
                if sid in tag_title(m["title"]):
                    rows.append((c, inf, pid, m["title"]))
            rows.sort(reverse=True)
            if rows:
                out.append(f"* **{label}**: " + "; ".join(
                    f"[{pid}](https://arxiv.org/abs/{pid}) ({c}) {t[:70]}" for c, _i, pid, t in rows[:args.per_field]))  # noqa: E501
        out.append("")

    if args.topics and Path(args.topics).exists():
        c = json.loads(Path(args.topics).read_text())
        wins = [w for w, _ in next(iter(c.values()))["windows"]]
        out += ["| probe | total | " + " | ".join(wins) + " |", "|---|---|" + "---|" * len(wins)]
        for name, v in c.items():
            out.append(f"| {name} | {v['total']} | " + " | ".join(str(n) for _, n in v["windows"]) + " |")  # noqa: E501
        out.append("")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
