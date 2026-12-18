"""Bulk-harvest bioRxiv preprints of one subject category (resumable), in the arXiv-harvest record format.

    eidothea harvest-biorxiv --category neuroscience --from 2024-10 --to 2026-09 \
        --out data/harvest/biorxiv_neuroscience

Why this exists: arXiv holds only a thin slice of neuroscience (q-bio.NC is about 110 papers a month);
wet-lab and systems neuroscience is posted to bioRxiv (about 1,100 to 1,300 postings a month in the
``neuroscience`` category, revisions included). The bioRxiv API (``api.biorxiv.org/details``) lists
every *version* of every preprint posted in a date window, 30 records per page, so a month costs about
40 requests. Only version-1 records are kept: their posting date is the first-submission date, and a
paper revised in the window would otherwise be counted twice.

Output matches ``harvest_arxiv_oai.py`` so ``analyze-sweep`` reads it unchanged
(``--taxonomy neuro --primary biorxiv:neuroscience``): the id is the DOI, ``categories`` is
``biorxiv:<category>``, ``journal_ref`` holds the DOI of the published journal version when there is
one. State: ``<out>/m_YYYY-MM.jsonl`` per finished month (skipped on restart), merged into
``<out>/records.jsonl.gz``. Requests are spaced by ``--gap`` seconds (default 1.5) and retried with
growing waits.
"""

from __future__ import annotations

import argparse
import calendar
import gzip
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from eidothea import dates

BASE = "https://api.biorxiv.org/details/biorxiv"
CODE_RE = re.compile(r"https?://(?:www\.)?(?:github|gitlab|huggingface)\.(?:com|io|co)/[^\s)\]}>,\"']+",
                     re.I)
_last = [0.0]


def get(url: str, gap: float) -> dict:
    for attempt in range(1, 12):
        wait = gap - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        p = subprocess.run(["curl", "-sS", "-L", "--max-time", "90", "-A", "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)",
                            "-w", "\n__HTTP__%{http_code}", url], capture_output=True, timeout=110)
        body, _, code = p.stdout.rpartition(b"\n__HTTP__")
        if code.strip() == b"200":
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                pass
        pause = min(10.0 * attempt, 120.0)
        print(f"  http {code.strip().decode() or '0'}; waiting {pause:.0f}s (attempt {attempt})", flush=True)
        time.sleep(pause)
    raise RuntimeError("giving up: " + url)


def to_record(x: dict) -> dict:
    authors = [a.strip() for a in x.get("authors", "").split(";") if a.strip()]
    abstract = " ".join(x.get("abstract", "").split())
    published = x.get("published", "")
    return {
        "id": x["doi"], "created": x["date"], "updated": x["date"],
        "title": " ".join(x.get("title", "").split()),
        "categories": f"biorxiv:{x.get('category', '').replace(' ', '_')}",
        "authors": authors[:6], "n_authors": len(authors),
        "comments": "", "journal_ref": "" if published in ("", "NA") else published,
        "doi": x["doi"], "license": x.get("license", ""), "abstract": abstract,
        "code": sorted(set(CODE_RE.findall(abstract))),
    }


def months(start: str, end: str):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--category", default="neuroscience")
    ap.add_argument("--from", dest="start", default=dates.months_ago(24), help="YYYY-MM (default: 24 months ago)")
    ap.add_argument("--to", default=dates.this_month(), help="YYYY-MM (default: this month)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--gap", type=float, default=1.5)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for y, m in months(args.start, args.to):
        fp = out / f"m_{y}-{m:02d}.jsonl"
        if fp.exists():
            continue
        last = calendar.monthrange(y, m)[1]
        interval = f"{y}-{m:02d}-01/{y}-{m:02d}-{last:02d}"
        rows: dict[str, dict] = {}
        cursor, total, seen = 0, None, 0
        while total is None or cursor < total:
            url = f"{BASE}/{interval}/{cursor}/json?category={args.category}"
            d = get(url, args.gap)
            msg = d["messages"][0]
            total = int(msg.get("total", 0))
            batch = d.get("collection", [])
            if not batch:
                break
            seen += len(batch)
            for x in batch:
                if x.get("version") == "1":
                    rows[x["doi"]] = to_record(x)
            cursor += len(batch)
        fp.write_text("\n".join(json.dumps(r) for r in rows.values()) + ("\n" if rows else ""))
        print(f"{args.category} {y}-{m:02d}: {len(rows)} new preprints of {seen} versions listed "
              f"(total {total})", flush=True)
    seen_ids: dict[str, dict] = {}
    for fp in sorted(out.glob("m_*.jsonl")):
        for line in fp.read_text().splitlines():
            r = json.loads(line)
            seen_ids[r["id"]] = r
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        for r in seen_ids.values():
            f.write(json.dumps(r) + "\n")
    print(f"merged {len(seen_ids)} records -> {out / 'records.jsonl.gz'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
