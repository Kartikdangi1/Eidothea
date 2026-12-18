"""BibTeX entries and a manifest for a list of arXiv ids.

    eidothea build-bibliography --ids-file reading_list.txt --out data/bibliography
    eidothea download-pdfs --manifest data/bibliography/manifest.json --no-limit

Looks the ids up in batches of 25 through the arXiv API (one request per batch) and writes

* ``papers.bib``: one ``@misc`` entry per paper, keyed ``lastname + year + first title keyword``
  (``song2023consistency``), with a letter added on a collision;
* ``manifest.json``: ``{id: {title, authors, year, bibkey}}``, which ``download-pdfs`` reads.

Ids that arXiv does not return (withdrawn, mistyped) are listed at the end.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from eidothea import arxiv
from eidothea.paths import data_dir

BATCH = 25
STOPWORDS = {
    "a", "an", "the", "of", "for", "and", "or", "in", "on", "with", "via", "to", "is", "are", "as", "by",
    "from", "towards", "toward", "robot", "robotic", "robots", "learning", "models", "model", "policy",
    "policies",
}


def bibkey(authors: list[str], year: str, title: str, used: set[str]) -> str:
    parts = authors[0].split() if authors else []
    last = re.sub(r"[^a-zA-Z]", "", parts[-1]).lower() if parts else "anon"
    words = re.findall(r"[a-zA-Z]+", title.lower())
    base = f"{last}{year}{next((w for w in words if w not in STOPWORDS and len(w) > 2), 'paper')}"
    key, suffix = base, ord("a")
    while key in used:
        key, suffix = f"{base}{chr(suffix)}", suffix + 1
    used.add(key)
    return key


def last_first(name: str) -> str:
    """``Jane Q. Doe`` -> ``Doe, Jane Q.`` (the form BibTeX parses most reliably)."""
    parts = name.split()
    return f"{parts[-1]}, {' '.join(parts[:-1])}" if len(parts) > 1 else name


def entry(key: str, pid: str, title: str, authors: list[str], year: str) -> str:
    names = " and ".join(last_first(a) for a in authors) or "Unknown"
    return (f"@misc{{{key},\n  author = {{{names}}},\n  title  = {{{title.replace('&', chr(92) + '&')}}},\n"
            f"  year   = {{{year}}},\n  eprint = {{{pid}}},\n  archivePrefix = {{arXiv}},\n"
            f"  howpublished = {{arXiv:{pid}}}\n}}\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea build-bibliography", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids-file", required=True, help="one arXiv id per line")
    ap.add_argument("--out", default=None, help="output directory (default: $EIDOTHEA_DATA/bibliography)")
    args = ap.parse_args(argv)
    ids = list(dict.fromkeys(arxiv.base_id(ln.split("|")[0])
                             for ln in Path(args.ids_file).read_text().splitlines() if ln.strip()))
    out = Path(args.out) if args.out else data_dir() / "bibliography"
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}
    used: set[str] = set()
    bib: list[str] = []
    for i in range(0, len(ids), BATCH):
        batch = ids[i:i + BATCH]
        try:
            records = arxiv.lookup(batch)
        except RuntimeError as exc:
            print(f"batch {i // BATCH + 1} failed: {exc}")
            continue
        for r in records:
            year = r["created"][:4] or "0000"
            key = bibkey(r["authors"], year, r["title"], used)
            manifest[r["id"]] = {"title": r["title"], "authors": r["authors"], "year": year, "bibkey": key}
            bib.append(entry(key, r["id"], r["title"], r["authors"], year))
            print(f"  {r['id']} [{key}] {r['title'][:70]}")
    (out / "papers.bib").write_text("\n".join(bib))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    missing = [i for i in ids if i not in manifest]
    print(f"{len(manifest)}/{len(ids)} papers -> {out}/papers.bib, manifest.json")
    if missing:
        print(f"not returned by arXiv ({len(missing)}): {', '.join(missing)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
