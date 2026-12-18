"""Build a topic corpus from a probe set's queries: a targeted alternative to a full OAI category harvest.

    eidothea harvest-arxiv-queries --set uq_whitebox --from 2016-01 --to 2026-12 --per-query 500 \
        --out data/harvest/uq_whitebox
    eidothea analyze-sweep data/harvest/uq_whitebox/records.jsonl.gz --taxonomy uq_whitebox \
        --since 2015-01-01 --primary cs.LG --out data/sweeps/uq_whitebox

Runs every query of a probe set (or ``--query name='...'``, repeatable) over a submission-date window,
sorted by arXiv relevance, keeping up to ``--per-query`` records each. Each query is saved to
``<out>/q_<name>.jsonl`` (skipped when it exists, so a run resumes), with its total hit count in
``<out>/counts.json``. All records are then merged, one per arXiv id, into ``<out>/records.jsonl.gz`` in
the format of ``harvest-arxiv-oai`` (so ``analyze-sweep`` reads it), with an extra ``queries`` field
listing the queries that found each paper. ``--ids`` adds known papers by arXiv id as the pseudo-query
``seed`` (outside the date window), for landmarks a relevance cap can miss.

A capped query is a sample, not a census: relevance ranking and keyword queries both miss papers, and
counts from this corpus are for triage only.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

from eidothea import arxiv, dates
from eidothea.probes import sets

PAGE = 250  # large pages answer slowly; 250 keeps each response well under the API timeout


def window(start: str, end: str) -> str:
    """``submittedDate`` clause for ``YYYY-MM`` .. ``YYYY-MM`` inclusive."""
    lo, hi = dates.arxiv_range(start, end)
    return f"submittedDate:[{lo} TO {hi}]"


def merge(per_query: dict[str, list[dict]]) -> list[dict]:
    """One record per arXiv id; ``queries`` lists every query that found it (sorted)."""
    seen: dict[str, dict] = {}
    for name in sorted(per_query):
        for r in per_query[name]:
            rec = seen.setdefault(r["id"], {**r, "queries": []})
            if name not in rec["queries"]:
                rec["queries"].append(name)
    for rec in seen.values():
        rec["queries"].sort()
    return list(seen.values())


def parse_query_args(items: list[str]) -> dict[str, str]:
    out = {}
    for item in items:
        name, sep, q = item.partition("=")
        if not sep or not name or not q:
            raise ValueError(f"--query must be name=QUERY, got {item!r}")
        out[name] = q
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea harvest-arxiv-queries", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--set", default=None, help="probe set whose queries to run")
    ap.add_argument("--query", action="append", default=[], metavar="NAME=QUERY", help="an extra query (repeatable)")
    ap.add_argument("--only", nargs="*", default=None, help="only these queries, or group prefixes")
    ap.add_argument("--from", dest="start", default="2016-01", help="first month, YYYY-MM")
    ap.add_argument("--to", dest="end", default=None, help="last month, YYYY-MM (default: this month)")
    ap.add_argument("--per-query", type=int, default=500, help="most relevant records kept per query")
    ap.add_argument("--ids", nargs="*", default=[], help="arXiv ids to add as the 'seed' pseudo-query")
    args = ap.parse_args(argv)
    queries = sets.select(sets.load(args.set), args.only) if args.set else {}
    queries.update(parse_query_args(args.query))
    if not queries and not args.ids:
        ap.error("no queries: pass --set, --query name=QUERY or --ids")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    counts_path = out / "counts.json"
    counts = json.loads(counts_path.read_text()) if counts_path.exists() else {}
    when = window(args.start, args.end or dates.this_month())
    for name, q in queries.items():
        fp = out / f"q_{name}.jsonl"
        if fp.exists() and name in counts:
            continue
        rows: list[dict] = []
        total = None
        while total is None or len(rows) < min(total, args.per_query):
            batch, total = arxiv.search(f"({q}) AND {when}", start=len(rows),
                                        max_results=min(PAGE, args.per_query - len(rows)))
            if not batch:
                break
            rows += batch
        fp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        counts[name] = {"query": q, "window": when, "total": total, "kept": len(rows)}
        counts_path.write_text(json.dumps(counts, indent=1))
        print(f"{name}: {len(rows)} kept of {total}", flush=True)
    if args.ids:
        seed: list[dict] = []
        for n in range(0, len(args.ids), 25):
            seed += arxiv.lookup([arxiv.base_id(i) for i in args.ids[n:n + 25]])
        (out / "q_seed.jsonl").write_text("".join(json.dumps(r) + "\n" for r in seed))
        counts["seed"] = {"ids": args.ids, "kept": len(seed)}
        counts_path.write_text(json.dumps(counts, indent=1))
        print(f"seed: {len(seed)} of {len(args.ids)} ids found", flush=True)
    per_query = {fp.stem[2:]: [json.loads(x) for x in fp.read_text().splitlines() if x.strip()]
                 for fp in sorted(out.glob("q_*.jsonl"))}
    merged = merge(per_query)
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r) + "\n" for r in merged)
    print(f"merged {len(merged)} records from {len(per_query)} queries -> {out / 'records.jsonl.gz'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
