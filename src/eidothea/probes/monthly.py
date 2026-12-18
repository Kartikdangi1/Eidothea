"""Run one arXiv API query month by month and keep full records (resumable).

    eidothea scan-arxiv-monthly --name robot_other \
        --query '(cat:cs.LG OR cat:cs.AI) AND (abs:robot OR abs:humanoid) ANDNOT cat:cs.RO' \
        --from 2024-10 --to 2026-09 --out data/harvest/robot_other

For a slice of arXiv that no single OAI set covers (``harvest-arxiv-oai`` is the bulk route for
whole categories). The query may use ``ANDNOT`` (rewritten to ``AND NOT``). Each month is fetched
page by page into ``<out>/m_YYYY-MM.jsonl`` (skipped when it exists), then merged into
``<out>/records.jsonl.gz`` in the record format of ``harvest-arxiv-oai``.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

from eidothea import arxiv, dates

PAGE = 1000


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea scan-arxiv-monthly", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--name", required=True, help="label printed in the progress lines")
    ap.add_argument("--query", required=True)
    ap.add_argument("--from", dest="start", default=None, help="first month, YYYY-MM (default: 24 months ago)")
    ap.add_argument("--to", dest="end", default=None, help="last month, YYYY-MM (default: this month)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sort", default="submittedDate", help="submittedDate or relevance")
    ap.add_argument("--max-per-month", type=int, default=20000)
    args = ap.parse_args(argv)
    end = args.end or dates.this_month()
    start = args.start or dates.shift(end, -23)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = args.query.replace("ANDNOT", "AND NOT")
    for month in dates.months(start, end):
        fp = out / f"m_{month}.jsonl"
        if fp.exists():
            continue
        lo, hi = dates.arxiv_range(month, month)
        rows: list[dict] = []
        total = None
        while total is None or len(rows) < min(total, args.max_per_month):
            batch, total = arxiv.search(f"({base}) AND submittedDate:[{lo} TO {hi}]", start=len(rows),
                                        max_results=PAGE, sort_by=args.sort, sort_order="ascending")
            if not batch:
                break
            rows += batch
        fp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(f"{args.name} {month}: {len(rows)} of {total}", flush=True)
    seen: dict[str, dict] = {}
    for fp in sorted(out.glob("m_*.jsonl")):
        for line in fp.read_text().splitlines():
            r = json.loads(line)
            seen[r["id"]] = r
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        f.writelines(json.dumps(r) + "\n" for r in seen.values())
    print(f"merged {len(seen)} records -> {out / 'records.jsonl.gz'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
