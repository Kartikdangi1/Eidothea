"""Builds a proper, citable bibliography for every arXiv paper referenced
across this project's research docs (data/KNOWLEDGE_GAPS.md and
friends) -- for thesis writing, which needs real BibTeX entries with correct
titles/authors/years, not just an arXiv ID buried in prose.

Takes a file of one arXiv ID per line (see --ids-file), batches them through
the arXiv Atom API's own multi-id lookup (id_list=id1,id2,...,idN in one
request -- far fewer requests than one-per-paper, still obeying the same
<=1 request/3s etiquette scan_arxiv_papers.py already established, between
BATCHES not between individual ids), and for each entry extracts title,
authors (scan_arxiv_papers.py's own Paper/_parse_entry does not capture
these -- added here, not duplicating what already exists), and publication
year.

Generates:
  - A BibTeX entry per paper, with a key in this project's own existing
    references.bib convention (lastname+year+keyword, e.g. "song2023consistency"),
    deduped against collisions.
  - A JSON manifest (arxiv_id -> {title, authors, year, bibkey}) other
    scripts (the PDF downloader, the papers README generator) read from,
    so metadata is fetched exactly once.

Reuses scan_arxiv_papers.py's RateLimiter/_curl_get/retry constants directly
rather than reimplementing arXiv-fetch plumbing a second time.

    eidothea build-papers-bibliography \\
        --ids-file /path/to/ids.txt --out-dir data/papers
"""
from __future__ import annotations

import argparse
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from eidothea.probes.scan_arxiv_papers import (  # noqa: E402
    API_URL,
    ATOM_NS,
    FETCH_RETRIES,
    RETRY_BACKOFF_S,
    TRANSIENT_ERRORS,
    RateLimiter,
    _curl_get,
    _text,
)

BATCH_SIZE = 25  # keeps the id_list query URL comfortably under typical length limits
MIN_INTERVAL_S = 3.0  # same arXiv etiquette floor as every other scanner/downloader here
REQUEST_TIMEOUT_S = 30

_STOPWORDS = {
    "a", "an", "the", "of", "for", "and", "or", "in", "on", "with", "via",
    "to", "is", "are", "as", "by", "from", "towards", "toward", "robot",
    "robotic", "robots", "learning", "models", "model", "policy", "policies",
}


def _fetch_batch(limiter: RateLimiter, ids: list[str]) -> list[ET.Element]:
    url = f"{API_URL}?id_list={','.join(ids)}&max_results={len(ids)}"
    for attempt in range(1, FETCH_RETRIES + 1):
        limiter.wait()
        try:
            data = _curl_get(url, REQUEST_TIMEOUT_S)
            root = ET.fromstring(data)
            return root.findall("a:entry", ATOM_NS)
        except TRANSIENT_ERRORS as exc:
            if attempt == FETCH_RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            print(f"  (batch fetch failed: {exc!r}, retry {attempt}/{FETCH_RETRIES} in {wait:.0f}s)")
            time.sleep(wait)
    raise RuntimeError("unreachable")


def _authors(entry: ET.Element) -> list[str]:
    names = []
    for author_el in entry.findall("a:author", ATOM_NS):
        name_el = author_el.find("a:name", ATOM_NS)
        if name_el is not None and name_el.text:
            names.append(name_el.text.strip())
    return names


def _last_name(full_name: str) -> str:
    parts = full_name.split()
    return re.sub(r"[^a-zA-Z]", "", parts[-1]).lower() if parts else "unknown"


def _bibkey(authors: list[str], year: str, title: str, used: set[str]) -> str:
    last = _last_name(authors[0]) if authors else "anon"
    words = re.findall(r"[a-zA-Z]+", title.lower())
    keyword = next((w for w in words if w not in _STOPWORDS and len(w) > 2), "paper")
    base = f"{last}{year}{keyword}"
    key = base
    suffix = ord("a")
    while key in used:
        key = f"{base}{chr(suffix)}"
        suffix += 1
    used.add(key)
    return key


def _lastname_first(full_name: str) -> str:
    """'Jianlan Luo' -> 'Luo, Jianlan' -- matches this project's existing
    references.bib convention (BibTeX parses either form, but "Last, First"
    is the more robust one for multi-word surnames)."""
    parts = full_name.split()
    if len(parts) < 2:
        return full_name
    return f"{parts[-1]}, {' '.join(parts[:-1])}"


def _bibtex_entry(bibkey: str, arxiv_id: str, title: str, authors: list[str], year: str) -> str:
    author_field = " and ".join(_lastname_first(a) for a in authors) if authors else "Unknown"
    # escape bare & (occasionally present in titles, e.g. "Learning & Control")
    safe_title = title.replace("&", r"\&")
    return (
        f"@misc{{{bibkey},\n"
        f"  author = {{{author_field}}},\n"
        f"  title  = {{{safe_title}}},\n"
        f"  year   = {{{year}}},\n"
        f"  howpublished = {{arXiv:{arxiv_id}}},\n"
        f"  eprint = {{{arxiv_id}}}\n"
        f"}}\n"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids-file", required=True, help="one arXiv id per line")
    ap.add_argument("--out-dir", default="data/papers")
    ap.add_argument("--min-interval", type=float, default=MIN_INTERVAL_S)
    args = ap.parse_args()

    ids = [line.strip() for line in Path(args.ids_file).read_text().splitlines() if line.strip()]
    print(f"{len(ids)} unique arXiv ids to fetch metadata for\n")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    limiter = RateLimiter(args.min_interval)
    manifest: dict[str, dict] = {}
    used_keys: set[str] = set()
    not_found: list[str] = []
    bib_entries: list[str] = []

    batches = [ids[i:i + BATCH_SIZE] for i in range(0, len(ids), BATCH_SIZE)]
    for batch_num, batch in enumerate(batches, 1):
        print(f"=== batch {batch_num}/{len(batches)} ({len(batch)} ids) ===")
        try:
            entries = _fetch_batch(limiter, batch)
        except Exception as exc:  # noqa: BLE001 -- report and continue with other batches
            print(f"  BATCH FAILED: {exc!r} -- ids in this batch will be marked not_found")
            not_found.extend(batch)
            continue

        found_ids = set()
        for entry in entries:
            raw_id = _text(entry, "id")
            full_id = raw_id.rsplit("/", 1)[-1]
            base_id = re.sub(r"v\d+$", "", full_id)
            title = " ".join(_text(entry, "title").split())
            published = _text(entry, "published")[:10]
            year = published[:4] if published else "0000"
            authors = _authors(entry)
            bibkey = _bibkey(authors, year, title, used_keys)
            manifest[base_id] = {
                "arxiv_id": base_id, "title": title, "authors": authors,
                "year": year, "bibkey": bibkey,
            }
            bib_entries.append(_bibtex_entry(bibkey, base_id, title, authors, year))
            found_ids.add(base_id)
            print(f"  {base_id} [{bibkey}] {title[:70]}")

        missing = [i for i in batch if re.sub(r"v\d+$", "", i) not in found_ids]
        if missing:
            print(f"  not returned by the API: {missing}")
            not_found.extend(missing)

    bib_path = out_dir / "papers.bib"
    bib_path.write_text("\n".join(bib_entries), encoding="utf-8")
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print("\n=== summary ===")
    print(f"fetched metadata for {len(manifest)}/{len(ids)} papers")
    print(f"wrote {bib_path} ({len(bib_entries)} entries)")
    print(f"wrote {manifest_path}")
    if not_found:
        print(f"\nNOT FOUND ({len(not_found)}, likely withdrawn/mistyped/very recent — "
              f"check manually): {not_found}")


if __name__ == "__main__":
    main()
