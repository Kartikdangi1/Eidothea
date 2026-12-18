"""Bulk-harvest arXiv metadata for one category set through OAI-PMH (resumable).

    eidothea harvest-arxiv-oai --set cs:cs:RO --from 2024-10-01 --out data/harvest/cs_RO

Why OAI-PMH: it is arXiv's supported bulk interface (1000 records per page, full abstracts,
all categories, comments, journal reference, DOI, licence), and unlike the search API it is
not throttled when used politely (one request every 3 seconds). The OAI datestamp is the
*last update* date, so a harvest from D also returns older papers revised after D; every
record keeps its ``created`` date and the merge step filters on it.

State: ``<out>/pages/page_NNNNN.jsonl`` (one parsed page each) and ``<out>/state.json`` with the
next resumption token, so a killed run continues where it stopped. ``--merge-only`` writes
``<out>/records.jsonl.gz`` from the pages.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from eidothea import dates

BASE = "https://oaipmh.arxiv.org/oai"
NS = {"o": "http://www.openarchives.org/OAI/2.0/", "a": "http://arxiv.org/OAI/arXiv/"}
CODE_RE = re.compile(r"https?://(?:www\.)?(?:github|gitlab|huggingface)\.(?:com|io|co)/[^\s)\]}>,\"']+",
                     re.I)
MIN_INTERVAL = 3.0


def fetch(url: str, retries: int = 8) -> bytes:
    """GET with curl; honour 503 Retry-After and back off on any failure."""
    for attempt in range(1, retries + 1):
        proc = subprocess.run(
            ["curl", "-sS", "-L", "--max-time", "180", "-A", "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)",
             "-D", "-", "-w", "\n__HTTP__%{http_code}", url],
            capture_output=True, timeout=200)
        out = proc.stdout
        head, _, rest = out.partition(b"\r\n\r\n")
        # follow-redirect chains leave several header blocks; the body is after the last
        while rest.startswith(b"HTTP/"):
            head, _, rest = rest.partition(b"\r\n\r\n")
        body, _, raw_code = rest.rpartition(b"\n__HTTP__")
        code = raw_code.strip().decode() or "0"
        if code == "200":
            return body
        wait = 15.0 * attempt
        m = re.search(rb"(?i)retry-after:\s*(\d+)", head)
        if m:
            wait = max(wait, float(m.group(1)) + 1)
        print(f"  http {code} (attempt {attempt}/{retries}); waiting {wait:.0f}s", flush=True)
        time.sleep(wait)
    raise RuntimeError(f"giving up on {url[:120]}")


def text(el: ET.Element | None) -> str:
    return " ".join((el.text or "").split()) if el is not None else ""


def parse_page(xml: bytes) -> tuple[list[dict], str | None, int | None]:
    root = ET.fromstring(xml)
    err = root.find("o:error", NS)
    if err is not None:
        if err.get("code") == "noRecordsMatch":
            return [], None, 0
        raise RuntimeError(f"OAI error {err.get('code')}: {err.text}")
    records = []
    for rec in root.findall(".//o:record", NS):
        meta = rec.find("o:metadata/a:arXiv", NS)
        header = rec.find("o:header", NS)
        if meta is None or (header is not None and header.get("status") == "deleted"):
            continue
        authors = []
        for au in meta.findall("a:authors/a:author", NS):
            name = f"{text(au.find('a:forenames', NS))} {text(au.find('a:keyname', NS))}".strip()
            authors.append(name)
        abstract = " ".join((meta.findtext("a:abstract", default="", namespaces=NS)).split())
        comments = text(meta.find("a:comments", NS))
        records.append({
            "id": text(meta.find("a:id", NS)),
            "created": text(meta.find("a:created", NS)),
            "updated": text(meta.find("a:updated", NS))
            or (text(header.find("o:datestamp", NS)) if header is not None else ""),
            "title": text(meta.find("a:title", NS)),
            "categories": text(meta.find("a:categories", NS)),
            "authors": authors[:6], "n_authors": len(authors),
            "comments": comments, "journal_ref": text(meta.find("a:journal-ref", NS)),
            "doi": text(meta.find("a:doi", NS)), "license": text(meta.find("a:license", NS)),
            "abstract": abstract,
            "code": sorted(set(CODE_RE.findall(abstract + " " + comments))),
        })
    tok = root.find(".//o:resumptionToken", NS)
    token = (tok.text or "").strip() if tok is not None else ""
    size = tok.get("completeListSize") if tok is not None else None
    total = int(size) if size else None
    return records, token or None, total


def merge(out: Path) -> None:
    seen: dict[str, dict] = {}
    for page in sorted((out / "pages").glob("page_*.jsonl")):
        for line in page.read_text().splitlines():
            r = json.loads(line)
            seen[r["id"]] = r
    with gzip.open(out / "records.jsonl.gz", "wt") as f:
        for r in seen.values():
            f.write(json.dumps(r) + "\n")
    print(f"merged {len(seen)} records -> {out / 'records.jsonl.gz'}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="cs:cs:RO")
    ap.add_argument("--from", dest="since", default=dates.months_ago(24) + "-01", help="YYYY-MM-DD (default: 24 months ago)")
    ap.add_argument("--until", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--merge-only", action="store_true")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "pages").mkdir(parents=True, exist_ok=True)
    if args.merge_only:
        merge(out)
        return 0
    state_path = out / "state.json"
    state: dict[str, Any] = (json.loads(state_path.read_text()) if state_path.exists()
                             else {"page": 0, "token": None, "done": False})
    if state["done"]:
        print("already complete")
        merge(out)
        return 0
    while True:
        if state["token"]:
            url = f"{BASE}?verb=ListRecords&resumptionToken={urllib.parse.quote(state['token'])}"
        else:
            q = {"verb": "ListRecords", "metadataPrefix": "arXiv", "set": args.set,
                 "from": args.since}
            if args.until:
                q["until"] = args.until
            url = f"{BASE}?{urllib.parse.urlencode(q, safe=':')}"
        started = time.monotonic()
        records, token, total = parse_page(fetch(url))
        state["page"] += 1
        (out / "pages" / f"page_{state['page']:05d}.jsonl").write_text(
            "\n".join(json.dumps(r) for r in records) + ("\n" if records else ""))
        state["token"], state["done"] = token, token is None
        state_path.write_text(json.dumps(state))
        print(f"page {state['page']}: {len(records)} records (list size {total}); "
              f"last created {records[-1]['created'] if records else '-'}", flush=True)
        if state["done"]:
            break
        time.sleep(max(0.0, MIN_INTERVAL - (time.monotonic() - started)))
    merge(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
