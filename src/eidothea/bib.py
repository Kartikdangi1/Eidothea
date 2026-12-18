"""Hand the store's papers to a reference manager: BibTeX, RIS, CSL-JSON, or straight into Zotero.

    eidothea cite --tag medical_robotics --format bibtex --out medrob.bib
    eidothea cite --tag robot_learning/vision_language_action_foundation_models --format ris --limit 50
    eidothea cite --ids 2303.04137 10.1109/cvpr.2016.90 --format csl-json
    eidothea cite --tag medical_robotics --zotero --collection ABCD1234   # needs ZOTERO_API_KEY, ZOTERO_USER_ID

BibTeX and RIS import into Zotero, Mendeley, EndNote, JabRef and Overleaf; CSL-JSON into Zotero and
pandoc. ``--zotero`` creates the items through the Zotero web API (``ZOTERO_GROUP_ID`` instead of
``ZOTERO_USER_ID`` for a group library), 50 per request.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata

from eidothea import config, http
from eidothea.store import Store

_CONF = re.compile(r"(?i)\b(conference|proceedings|symposium|workshop|congress|miccai|neurips|icml|iclr|icra|iros|"
                   r"cvpr|iccv|eccv|corl|rss|aaai|ijcai|acl|emnlp)\b")


def kind(p: dict) -> str:
    """``article``, ``inproceedings``, ``preprint``, ``dataset`` or ``misc``."""
    t, venue = (p.get("type") or "").lower(), p.get("venue") or ""
    if t in ("dataset", "software"):
        return "dataset"
    if p.get("arxiv") and (not venue or venue.lower() == "arxiv"):
        return "preprint"
    if t in ("proceedings-article", "inproceedings", "conference") or _CONF.search(venue):
        return "inproceedings"
    if venue:
        return "article"
    return "misc"


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def key(p: dict, used: set[str]) -> str:
    first = (p.get("authors") or ["anon"])[0]
    surname = re.sub(r"[^a-z]", "", _ascii(first.split(",")[0] if "," in first else first.split()[-1]).lower()) \
        if first.strip() else "anon"
    word = next((w for w in re.findall(r"[a-z]+", _ascii(p.get("title") or "").lower()) if len(w) > 3), "paper")
    base = f"{surname or 'anon'}{p.get('year') or ''}{word}"
    k, n = base, 1
    while k in used:
        n += 1
        k = f"{base}{chr(96 + n) if n < 27 else n}"
    used.add(k)
    return k


def _bib_escape(s: str) -> str:
    return re.sub(r"([&%#_$])", r"\\\1", str(s)).replace("{", "\\{").replace("}", "\\}")


def bibtex(papers: list[dict]) -> str:
    used: set[str] = set()
    out = []
    for p in papers:
        k = kind(p)
        entry = {"inproceedings": "inproceedings", "article": "article", "dataset": "misc", "preprint": "misc"}.get(k, "misc")
        fields = {"title": "{" + _bib_escape(p.get("title") or "") + "}",
                  "author": " and ".join(_bib_escape(a) for a in p.get("authors") or []),
                  "year": p.get("year") or "", "doi": p.get("doi") or "", "url": p.get("url") or "",
                  "abstract": _bib_escape(p.get("abstract") or "")}
        if k == "inproceedings":
            fields["booktitle"] = _bib_escape(p.get("venue") or "")
        elif k == "article":
            fields["journal"] = _bib_escape(p.get("venue") or "")
        if p.get("arxiv"):
            fields.update(eprint=p["arxiv"], archivePrefix="arXiv")
        if k == "dataset":
            fields["howpublished"] = _bib_escape(p.get("venue") or "dataset")
        body = ",\n".join(f"  {f} = {{{v}}}" if not str(v).startswith("{") else f"  {f} = {v}"
                          for f, v in fields.items() if v)
        out.append(f"@{entry}{{{key(p, used)},\n{body}\n}}")
    return "\n\n".join(out) + "\n"


def ris(papers: list[dict]) -> str:
    ty = {"article": "JOUR", "inproceedings": "CPAPER", "preprint": "UNPB", "dataset": "DATA", "misc": "GEN"}
    out = []
    for p in papers:
        k = kind(p)
        lines = [f"TY  - {ty[k]}", f"TI  - {p.get('title') or ''}"]
        lines += [f"AU  - {a}" for a in p.get("authors") or []]
        for tag, value in (("PY", p.get("year")), ("T2", p.get("venue") if k in ("article", "inproceedings") else ""),
                           ("DO", p.get("doi")), ("UR", p.get("url")), ("AB", p.get("abstract"))):
            if value:
                lines.append(f"{tag}  - {value}")
        if p.get("arxiv"):
            lines.append(f"N1  - arXiv:{p['arxiv']}")
        out.append("\n".join([*lines, "ER  - "]))
    return "\n\n".join(out) + "\n"


def _name(a: str) -> dict:
    if "," in a:
        family, given = (x.strip() for x in a.split(",", 1))
    else:
        parts = a.split()
        family, given = (parts[-1], " ".join(parts[:-1])) if len(parts) > 1 else (a, "")
    return {"family": family, "given": given}


def csl(papers: list[dict]) -> list[dict]:
    ty = {"article": "article-journal", "inproceedings": "paper-conference", "preprint": "article",
          "dataset": "dataset", "misc": "document"}
    used: set[str] = set()
    out = []
    for p in papers:
        k = kind(p)
        item = {"id": key(p, used), "type": ty[k], "title": p.get("title") or "",
                "author": [_name(a) for a in p.get("authors") or []], "DOI": p.get("doi") or None,
                "URL": p.get("url") or None, "abstract": p.get("abstract") or None,
                "container-title": p.get("venue") if k in ("article", "inproceedings") else None,
                "issued": {"date-parts": [[int(p["year"])]]} if p.get("year") else None}
        if p.get("arxiv"):
            item.update(number=f"arXiv:{p['arxiv']}", publisher="arXiv")
        out.append({k2: v for k2, v in item.items() if v})
    return out


def zotero_items(papers: list[dict], collection: str = "") -> list[dict]:
    ty = {"article": "journalArticle", "inproceedings": "conferencePaper", "preprint": "preprint",
          "dataset": "dataset", "misc": "document"}
    items = []
    for p in papers:
        k = kind(p)
        it = {"itemType": ty[k], "title": p.get("title") or "", "abstractNote": p.get("abstract") or "",
              "date": str(p.get("date") or p.get("year") or ""), "url": p.get("url") or "",
              "creators": [{"creatorType": "author", "firstName": n["given"], "lastName": n["family"]}
                           for n in map(_name, p.get("authors") or [])],
              "tags": [{"tag": "eidothea"}], "collections": [collection] if collection else []}
        if k in ("article", "inproceedings", "preprint"):
            it["DOI"] = p.get("doi") or ""
        if k == "article":
            it["publicationTitle"] = p.get("venue") or ""
        elif k == "inproceedings":
            it["proceedingsTitle"] = p.get("venue") or ""
        elif k == "preprint" and p.get("arxiv"):
            it.update(repository="arXiv", archiveID=f"arXiv:{p['arxiv']}")
        items.append(it)
    return items


def push_zotero(papers: list[dict], collection: str = "") -> dict:
    """Create the papers as items in a Zotero library; returns counts."""
    if not config.has("ZOTERO_API_KEY") or not (config.has("ZOTERO_USER_ID") or config.has("ZOTERO_GROUP_ID")):
        raise RuntimeError("set ZOTERO_API_KEY and ZOTERO_USER_ID (or ZOTERO_GROUP_ID)")
    lib = f"groups/{config.get('ZOTERO_GROUP_ID')}" if config.has("ZOTERO_GROUP_ID") else \
        f"users/{config.get('ZOTERO_USER_ID')}"
    headers = {"Zotero-API-Key": config.get("ZOTERO_API_KEY"), "Zotero-API-Version": "3"}
    items = zotero_items(papers, collection)
    made = failed = 0
    for i in range(0, len(items), 50):
        r = http.post_json(f"https://api.zotero.org/{lib}/items", items[i:i + 50], headers=headers, attempts=3)
        made += len(r.get("successful") or {})
        failed += len(r.get("failed") or {})
    return {"sent": len(items), "created": made, "failed": failed}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="eidothea cite", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tag", default="", help="a set or set/probe")
    ap.add_argument("--ids", nargs="*", help="these papers (arXiv ids, DOIs, URLs)")
    ap.add_argument("--format", choices=["bibtex", "ris", "csl-json"], default="bibtex")
    ap.add_argument("--order", choices=["cited", "new", "added"], default="cited")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", help="file to write (default: standard output)")
    ap.add_argument("--zotero", action="store_true", help="create the items in your Zotero library instead")
    ap.add_argument("--collection", default="", help="Zotero collection key")
    ap.add_argument("--store")
    args = ap.parse_args(argv)
    if not args.tag and not args.ids:
        ap.error("pass --tag or --ids")
    store = Store(args.store)
    if args.ids:
        papers = store.get_many(args.ids)
    else:
        papers = store.papers(tag=args.tag, order=args.order, limit=args.limit)
    if args.zotero:
        print(json.dumps(push_zotero(papers, args.collection)))
        return 0
    text = {"bibtex": bibtex, "ris": ris}.get(args.format, lambda ps: json.dumps(csl(ps), indent=1))(papers)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text)
        print(f"{len(papers)} papers -> {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
