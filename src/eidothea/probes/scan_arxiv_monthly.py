"""Run one arXiv API query month by month (resumable, politely paced) and keep full records.

    eidothea scan-arxiv-monthly --name robot_other \
        --query '(cat:cs.LG OR cat:cs.AI) AND (abs:robot OR abs:humanoid) ANDNOT cat:cs.RO' \
        --from 2024-10 --to 2026-10 --out /tmp/api/robot_other

The query may use ``ANDNOT`` (rewritten to ``AND NOT``). Each month is fetched as submission-date
windows, page by page, into ``<out>/m_YYYY-MM.jsonl`` (skipped when it exists), then merged into
``<out>/records.jsonl.gz`` in the same record format as ``harvest_arxiv_oai.py``. A 429 from arXiv
is retried with growing waits; requests are at least 3.5 seconds apart.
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
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
      "o": "http://a9.com/-/spec/opensearch/1.1/"}
CODE_RE = re.compile(r"https?://(?:www\.)?(?:github|gitlab|huggingface)\.(?:com|io|co)/[^\s)\]}>,\"']+",
                     re.I)
PAGE = 1000
GAP = 3.5
_last = [0.0]


def get(url: str) -> bytes:
    for attempt in range(1, 12):
        wait = GAP - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        p = subprocess.run(["curl", "-sS", "-L", "--max-time", "120", "-A", "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)",  # noqa: E501
                            "-w", "\n__HTTP__%{http_code}", url], capture_output=True, timeout=140)
        body, _, code = p.stdout.rpartition(b"\n__HTTP__")
        if code.strip() == b"200":
            return body
        pause = min(20.0 * attempt, 180.0)
        print(f"  http {code.strip().decode() or '0'}; waiting {pause:.0f}s (attempt {attempt})",
              flush=True)
        time.sleep(pause)
    raise RuntimeError("giving up: " + url[:150])


def text(el: ET.Element | None) -> str:
    return " ".join((el.text or "").split()) if el is not None else ""


def parse(xml: bytes) -> tuple[list[dict], int]:
    root = ET.fromstring(xml)
    total = int(root.findtext("o:totalResults", default="0", namespaces=NS))
    out = []
    for e in root.findall("a:entry", NS):
        pid = re.sub(r"v\d+$", "", text(e.find("a:id", NS)).rsplit("/", 1)[-1])
        authors = [text(a.find("a:name", NS)) for a in e.findall("a:author", NS)]
        cats = [c.get("term", "") for c in e.findall("a:category", NS)]
        abstract = text(e.find("a:summary", NS))
        comments = text(e.find("x:comment", NS))
        out.append({
            "id": pid, "created": text(e.find("a:published", NS))[:10],
            "updated": text(e.find("a:updated", NS))[:10], "title": text(e.find("a:title", NS)),
            "categories": " ".join(cats), "authors": authors[:6], "n_authors": len(authors),
            "comments": comments, "journal_ref": text(e.find("x:journal_ref", NS)),
            "doi": text(e.find("x:doi", NS)), "license": "", "abstract": abstract,
            "code": sorted(set(CODE_RE.findall(abstract + " " + comments)))})
    return out, total


def months(start: str, end: str):
    y, m = map(int, start.split("-"))
    ey, em = map(int, end.split("-"))
    while (y, m) <= (ey, em):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--query", required=True)
    ap.add_argument("--from", dest="start", default="2024-10")
    ap.add_argument("--to", default="2026-10")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sort", default="submittedDate", help="submittedDate or relevance")
    ap.add_argument("--max-per-month", type=int, default=20000)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    base = args.query.replace("ANDNOT", "AND NOT")
    for y, m in months(args.start, args.to):
        fp = out / f"m_{y}-{m:02d}.jsonl"
        if fp.exists():
            continue
        last = calendar.monthrange(y, m)[1]
        q = f"({base}) AND submittedDate:[{y}{m:02d}010000 TO {y}{m:02d}{last}2359]"
        rows: list[dict] = []
        start, total = 0, None
        while total is None or start < min(total, args.max_per_month):
            params = {"search_query": q, "start": start, "max_results": PAGE,
                      "sortBy": args.sort, "sortOrder": "ascending"}
            batch, total = parse(get(f"{API}?{urllib.parse.urlencode(params)}"))
            if not batch:
                break
            rows += batch
            start += PAGE
        fp.write_text("\n".join(json.dumps(r) for r in rows) + ("\n" if rows else ""))
        print(f"{args.name} {y}-{m:02d}: {len(rows)} of {total}", flush=True)
    seen: dict[str, dict] = {}
    for fp in sorted(out.glob("m_*.jsonl")):
        for line in fp.read_text().splitlines():
            r = json.loads(line)
            seen[r["id"]] = r
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        for r in seen.values():
            f.write(json.dumps(r) + "\n")
    print(f"merged {len(seen)} records -> {out / 'records.jsonl.gz'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
