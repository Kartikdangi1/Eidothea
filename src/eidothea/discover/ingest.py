"""Add papers you already have: links, ids and reference-manager or Google Scholar exports.

    eidothea ingest 2507.07969 10.1109/ICRA.2025.1 https://proceedings.mlr.press/v270/grannen25a.html
    eidothea import-refs scholar.bib --source scholar          # Google Scholar "Cite -> BibTeX", My library export
    eidothea import-refs pop.csv --source scholar              # Publish or Perish CSV (Google Scholar results)
    eidothea import-refs zotero.ris --tag robot_learning/reading_list

``ingest`` resolves each item: an arXiv id through the arXiv API, a DOI through OpenAlex (falling back
to the publisher's page), any other URL through its ``citation_*`` meta tags. ``import-refs`` reads
BibTeX, RIS or CSV (columns such as Title, Authors, Year, DOI, Source/Publication, ArticleURL). Every
paper is tagged with the probes it matches, plus ``--tag`` when given, and merged into the store.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import time
from pathlib import Path

from eidothea import arxiv, http, pagemeta
from eidothea.discover.run import Tagger, store_record
from eidothea.discover.sources import OpenAlexSource
from eidothea.store import Store, norm_arxiv, norm_doi


def resolve(item: str, oa: OpenAlexSource | None = None) -> dict:
    """A paper record for an arXiv id, DOI or URL; {} when nothing is found."""
    oa = oa or OpenAlexSource()
    a = norm_arxiv(item)
    if a:
        recs = arxiv.lookup([a])
        if recs:
            r = recs[0]
            return {"title": r["title"], "arxiv": r["id"], "date": r["created"], "abstract": r["abstract"],
                    "authors": r["authors"], "categories": r["categories"], "doi": r["doi"], "code": r["code"],
                    "venue": "arXiv", "url": f"https://arxiv.org/abs/{r['id']}"}
    d = norm_doi(item)
    if d:
        recs = oa.by_ids([d], key="doi")
        if recs:
            return recs[0]
        item = f"https://doi.org/{d}"
    if item.startswith("http"):
        resp = http.get(item, attempts=3)
        if resp.ok:
            return pagemeta.parse(resp.text(), item)
    return {}


# ------------------------------------------------------------------------------------------------- parsers

def _bib_value(raw: str) -> str:
    v = raw.strip().rstrip(",").strip()
    if v[:1] in "{\"" and v[-1:] in "}\"":
        v = v[1:-1]
    return re.sub(r"\s+", " ", re.sub(r"[{}]", "", v)).strip()


def parse_bibtex(text: str) -> list[dict]:
    out = []
    for m in re.finditer(r"@(\w+)\s*\{", text):
        if m.group(1).lower() in ("comment", "string", "preamble"):
            continue
        i, depth = m.end(), 1
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        body = text[m.end():i - 1]
        fields = {}
        for f in re.finditer(r"(\w+)\s*=\s*(\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\"[^\"]*\"|[^,\n]+)", body):
            fields[f.group(1).lower()] = _bib_value(f.group(2))
        if not fields.get("title"):
            continue
        arx = re.search(r"(?i)arxiv[:\s/]*(\d{4}\.\d{4,5})", " ".join(
            fields.get(k, "") for k in ("eprint", "journal", "url", "note", "archiveprefix", "howpublished")))
        if not arx and "arxiv" in fields.get("archiveprefix", "").lower():
            arx = re.match(r"(\d{4}\.\d{4,5})", fields.get("eprint", ""))
        out.append({"title": fields["title"], "authors": fields.get("author", ""), "year": fields.get("year"),
                    "doi": fields.get("doi", ""), "arxiv": arx.group(1) if arx else fields.get("url", ""),
                    "venue": fields.get("journal") or fields.get("booktitle") or "", "abstract": fields.get("abstract", ""),
                    "url": fields.get("url", "")})
    return out


def parse_ris(text: str) -> list[dict]:
    out, cur = [], {}
    for line in text.splitlines():
        m = re.match(r"^([A-Z][A-Z0-9])  - ?(.*)$", line)
        if not m:
            continue
        tag, val = m.group(1), m.group(2).strip()
        if tag == "ER":
            if cur.get("title"):
                out.append(cur)
            cur = {}
        elif tag in ("TI", "T1"):
            cur["title"] = val
        elif tag in ("AU", "A1"):
            cur.setdefault("authors", []).append(val)
        elif tag in ("PY", "Y1", "DA"):
            cur.setdefault("year", val[:4])
        elif tag == "DO":
            cur["doi"] = val
        elif tag in ("JO", "JF", "T2", "BT"):
            cur.setdefault("venue", val)
        elif tag == "AB":
            cur["abstract"] = val
        elif tag == "UR":
            cur.setdefault("url", val)
            cur.setdefault("arxiv", val)
    return out


def parse_csv(text: str) -> list[dict]:
    rows = csv.DictReader(io.StringIO(text))
    out = []
    for r in rows:
        low = {k.strip().lower(): (v or "").strip() for k, v in r.items() if k}
        title = low.get("title") or low.get("article title")
        if not title:
            continue
        out.append({"title": title, "authors": low.get("authors") or low.get("author", ""),
                    "year": low.get("year") or low.get("publication year"), "doi": low.get("doi", ""),
                    "venue": low.get("source") or low.get("publication") or low.get("journal", ""),
                    "abstract": low.get("abstract", ""), "url": low.get("articleurl") or low.get("url", ""),
                    "arxiv": low.get("articleurl") or low.get("url", ""),
                    "cited_by": int(low["cites"]) if low.get("cites", "").isdigit() else None})
    return out


def parse_refs(path: Path) -> list[dict]:
    text = path.read_text(errors="replace")
    head = text.lstrip()[:200]
    if head.startswith("@") or re.search(r"@\w+\s*\{", text[:2000]):
        recs = parse_bibtex(text)
    elif re.match(r"TY  -", head):
        recs = parse_ris(text)
    else:
        recs = parse_csv(text)
    for r in recs:
        if isinstance(r.get("authors"), str):
            sep = r"\s+and\s+" if " and " in r["authors"] else ";" if ";" in r["authors"] else ","
            r["authors"] = [a.strip() for a in re.split(sep, r["authors"]) if a.strip()]
    return recs


def main_ingest(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea ingest", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("items", nargs="+", help="arXiv ids, DOIs or paper URLs")
    ap.add_argument("--tag", default="", help="extra tag for these papers (e.g. set/reading_list)")
    ap.add_argument("--store", default=None)
    args = ap.parse_args(argv)
    store, tagger, oa, run = Store(args.store), Tagger(), OpenAlexSource(), "ingest-" + time.strftime("%Y%m%d-%H%M%S")
    failed = 0
    for item in args.items:
        rec = resolve(item, oa)
        if not rec.get("title"):
            print(f"  not found: {item}")
            failed += 1
            continue
        _kept, added = store_record(store, tagger, rec, "ingest", run, origin=args.tag)
        pid = store.find(rec) or store.resolve(item)
        print(f"  {'added' if added else 'merged'}: {rec['title'][:80]}  -> {store.get(pid)['id'] if pid else '?'}")
    return 1 if failed == len(args.items) else 0


def main_import(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea import-refs", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="BibTeX, RIS or CSV files")
    ap.add_argument("--source", default="import", help="source label, e.g. scholar, zotero (default: import)")
    ap.add_argument("--tag", default="", help="extra tag for every imported paper")
    ap.add_argument("--store", default=None)
    args = ap.parse_args(argv)
    store, tagger, run = Store(args.store), Tagger(), "import-" + time.strftime("%Y%m%d-%H%M%S")
    total = added_n = 0
    for f in args.files:
        recs = parse_refs(Path(f))
        for rec in recs:
            _kept, added = store_record(store, tagger, rec, f"import:{args.source}", run, origin=args.tag)
            added_n += added
        total += len(recs)
        print(f"  {f}: {len(recs)} references")
    print(f"{total} references, {added_n} new to the store ({store.path})")
    return 0


if __name__ == "__main__":
    sys.exit(main_ingest())
