"""Topic probes against the arXiv API: matches per half-year window plus the most relevant papers.

    eidothea scan-arxiv-topics --set neuro --out data/scans/neuro
    eidothea build-catalog data/scans/neuro

For each probe of a set (``eidothea.probes.sets``) this records, over ``--from`` to ``--to``
(default: the last 24 months),

* the number of matching papers in each half-year window (is the topic growing?), and
* the ``--top`` most relevant papers (arXiv relevance ranking) with full abstracts.

Writes the scan layout of ``eidothea.scans``. Finished probes are skipped, so a stopped run resumes.
Five API requests per probe, one every 3 s as arXiv's API terms ask: a 40-probe set takes about
10 minutes. For speed across many sources use ``eidothea discover`` instead.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from eidothea import arxiv, dates, scans
from eidothea.probes import sets


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea scan-arxiv-topics", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, help=f"probe set: {', '.join(sets.BUILTIN)} or a module path")
    ap.add_argument("--out", required=True)
    ap.add_argument("--from", dest="start", default=None, help="first month, YYYY-MM (default: 24 months ago)")
    ap.add_argument("--to", dest="end", default=None, help="last month, YYYY-MM (default: this month)")
    ap.add_argument("--window", type=int, default=6, help="months per counting window")
    ap.add_argument("--top", type=int, default=100, help="papers kept per probe")
    ap.add_argument("--only", nargs="*", default=None, help="only these probes, or group prefixes such as sim_")
    args = ap.parse_args(argv)
    end = args.end or dates.this_month()
    start = args.start or dates.shift(end, -23)
    probe_set = sets.load(args.set)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    scans.write_meta(out, {"set": args.set, "kind": "topics", "from": start, "to": end})
    counts_path = out / "counts.json"
    counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
    lo, hi = dates.arxiv_range(start, end)
    for name, q in sets.select(probe_set, args.only).items():
        if (out / f"{name}.jsonl").exists() and name in counts:
            continue
        per = []
        for label, a, b in dates.windows(start, end, args.window):
            wa, wb = dates.arxiv_range(a, b)
            _, total = arxiv.search(f"({q}) AND submittedDate:[{wa} TO {wb}]", max_results=1)
            per.append([label, total])
        rows, total = arxiv.search(f"({q}) AND submittedDate:[{lo} TO {hi}]", max_results=args.top)
        (out / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        counts[name] = {"windows": per, "total": total, "query": q}
        counts_path.write_text(json.dumps(counts, indent=1))
        print(f"{name}: total {total}; per window {[c for _, c in per]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
