"""The paper store: one SQLite file holding every paper from every source, each paper once.

The same work turns up as an arXiv preprint, a journal or conference version, an OpenReview
submission, an OpenAlex record and a line in somebody's BibTeX. The store merges them:

1. by any shared identifier (arXiv id, DOI, OpenAlex id, Semantic Scholar id, PubMed id), and
2. failing that, by a fuzzy title match within a block of similar titles, with the year within one and
   the first author's surname equal when both sides have one.

Missing fields are filled in from each new sighting; ``seen`` records which source and probe found it.

A paper's public id is its arXiv id, else its DOI, else ``openalex:W...``, else ``s2:...``: the same ids
``fetch-fulltext`` and ``summarize`` use.
"""

from __future__ import annotations

import difflib
import json
import re
import sqlite3
import threading
import time
import unicodedata
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from eidothea.paths import data_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS papers (
    pid INTEGER PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '', ntitle TEXT NOT NULL DEFAULT '', year INTEGER, date TEXT,
    venue TEXT, type TEXT, doi TEXT, arxiv TEXT, openalex TEXT, s2 TEXT, pmid TEXT,
    authors TEXT, first_author TEXT, abstract TEXT, url TEXT, pdf_url TEXT, categories TEXT,
    cited_by INTEGER, code TEXT, added TEXT, updated TEXT
);
CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, pid INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS blocks (block TEXT NOT NULL, pid INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS blocks_block ON blocks(block);
CREATE TABLE IF NOT EXISTS seen (
    pid INTEGER NOT NULL, source TEXT NOT NULL, tag TEXT NOT NULL DEFAULT '', run TEXT, at TEXT,
    PRIMARY KEY (pid, source, tag)
);
CREATE INDEX IF NOT EXISTS seen_tag ON seen(tag);
CREATE TABLE IF NOT EXISTS signals (
    pid INTEGER NOT NULL, kind TEXT NOT NULL, value REAL, url TEXT NOT NULL DEFAULT '', at TEXT,
    PRIMARY KEY (pid, kind, url)
);
"""

FIELDS = ("title", "year", "date", "venue", "type", "doi", "arxiv", "openalex", "s2", "pmid", "authors",
          "abstract", "url", "pdf_url", "categories", "cited_by", "code")
_STOP = {"a", "an", "the", "on", "of", "for", "in", "to", "and", "with", "towards", "toward", "via", "from", "is"}
TITLE_MATCH = 0.92


def default_path() -> Path:
    return data_dir() / "papers.db"


# ----------------------------------------------------------------------------------------------- identifiers

def norm_doi(doi: str | None) -> str:
    d = (doi or "").strip().lower()
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", d)
    return d if d.startswith("10.") else ""


def norm_arxiv(value: str | None) -> str:
    v = (value or "").strip()
    v = re.sub(r"^(https?://(www\.|export\.)?arxiv\.org/(abs|pdf|html)/|arxiv:\s*)", "", v, flags=re.I)
    v = re.sub(r"\.pdf$", "", v)
    m = re.fullmatch(r"(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Za-z]{2})?/\d{7})(v\d+)?", v)
    return m.group(1) if m else ""


def arxiv_from_doi(doi: str) -> str:
    m = re.fullmatch(r"10\.48550/arxiv\.(.+)", doi)
    return norm_arxiv(m.group(1)) if m else ""


def norm_openalex(value: str | None) -> str:
    m = re.search(r"(W\d+)$", (value or "").strip(), re.I)
    return m.group(1).upper() if m else ""


def normalize_title(title: str) -> str:
    t = unicodedata.normalize("NFKD", title or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    t = re.sub(r"\$[^$]*\$", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def surname(author: str) -> str:
    a = (author or "").strip()
    if "," in a:
        a = a.split(",")[0]
    else:
        a = a.split()[-1] if a.split() else ""
    return normalize_title(a).replace(" ", "")


def title_block(ntitle: str) -> str:
    words = [w for w in ntitle.split() if w not in _STOP]
    return " ".join(words[:2])


def _author_name(a) -> str:
    if isinstance(a, dict):
        a = a.get("name") or a.get("fullName") or a.get("display_name") or \
            " ".join(str(a.get(k) or "") for k in ("given", "family")).strip()
    return str(a or "").strip()


def clean_record(rec: dict) -> dict:
    """A record from any source, with identifiers normalized and types fixed."""
    r: dict[str, Any] = {k: rec.get(k) for k in FIELDS if rec.get(k) not in (None, "", [], {})}
    doi = norm_doi(r.get("doi"))
    arx = norm_arxiv(r.get("arxiv")) or arxiv_from_doi(doi)
    r["doi"], r["arxiv"] = doi, arx
    r["openalex"] = norm_openalex(r.get("openalex"))
    if isinstance(r.get("authors"), str):
        r["authors"] = [a.strip() for a in re.split(r"\s+and\s+|;", r["authors"]) if a.strip()]
    if isinstance(r.get("authors"), list):  # some APIs give {"name": ...} or {"given": ..., "family": ...}
        r["authors"] = [n for n in (_author_name(a) for a in r["authors"]) if n]
    if r.get("year") not in (None, ""):
        try:
            r["year"] = int(str(r["year"])[:4])
        except ValueError:
            r.pop("year")
    if not r.get("year") and r.get("date"):
        m = re.match(r"(\d{4})", str(r["date"]))
        if m:
            r["year"] = int(m.group(1))
    r["title"] = re.sub(r"\s+", " ", r.get("title") or "").strip().rstrip(".")
    return {k: v for k, v in r.items() if v not in (None, "", [], {})}


def public_id(row: dict) -> str:
    return (row.get("arxiv") or row.get("doi") or (f"openalex:{row['openalex']}" if row.get("openalex") else "")
            or (f"s2:{row['s2']}" if row.get("s2") else "") or f"pid:{row['pid']}")


def aliases_of(r: dict) -> list[str]:
    out = []
    for k in ("arxiv", "doi", "openalex", "s2", "pmid"):
        if r.get(k):
            out.append(f"{k}:{str(r[k]).lower() if k == 'doi' else r[k]}")
    if r.get("doi") and r.get("arxiv"):
        out.append(f"doi:10.48550/arxiv.{r['arxiv'].lower()}")
    return out


def parse_id(value: str) -> list[str]:
    """Aliases to look up for a user-given id: arXiv id or URL, DOI or URL, ``openalex:W..``, ``s2:..``."""
    v = value.strip()
    if v.startswith(("openalex:", "s2:", "pmid:", "pid:")):
        k, _, rest = v.partition(":")
        return [f"{k}:{norm_openalex(rest) if k == 'openalex' else rest}"]
    out = []
    if norm_arxiv(v):
        out.append(f"arxiv:{norm_arxiv(v)}")
    if norm_doi(v):
        d = norm_doi(v)
        out.append(f"doi:{d}")
        if arxiv_from_doi(d):
            out.append(f"arxiv:{arxiv_from_doi(d)}")
    if norm_openalex(v) and "openalex" in v.lower():
        out.append(f"openalex:{norm_openalex(v)}")
    return out


# -------------------------------------------------------------------------------------------------- store

class Store:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")   # safe with WAL, much faster commits
        self.lock = threading.RLock()

    def close(self) -> None:
        self.db.close()

    # ---------------------------------------------------------------------------------------------- lookup
    def find(self, rec: dict) -> int | None:
        """The pid of a stored paper that is the same work as ``rec`` (cleaned), if any."""
        for a in aliases_of(rec):
            row = self.db.execute("SELECT pid FROM aliases WHERE alias=?", (a,)).fetchone()
            if row:
                return row[0]
        nt = normalize_title(rec.get("title", ""))
        if len(nt) < 12:
            return None
        fa = surname((rec.get("authors") or [""])[0]) if rec.get("authors") else ""
        best, best_score = None, TITLE_MATCH
        for row in self.db.execute(
                "SELECT p.pid, p.ntitle, p.year, p.first_author FROM blocks b JOIN papers p ON p.pid=b.pid "
                "WHERE b.block=?", (title_block(nt),)):
            score = difflib.SequenceMatcher(None, nt, row["ntitle"]).ratio()
            if score < best_score:
                continue
            if rec.get("year") and row["year"] and abs(int(rec["year"]) - int(row["year"])) > 1:
                continue
            if fa and row["first_author"] and fa != row["first_author"]:
                continue
            best, best_score = row["pid"], score
        return best

    def resolve(self, value: str) -> int | None:
        """pid for a user-given id (arXiv id, DOI, URL, ``openalex:W..``, ``pid:N``) or exact title."""
        if value.startswith("pid:") and value[4:].isdigit():
            return int(value[4:])
        for a in parse_id(value):
            row = self.db.execute("SELECT pid FROM aliases WHERE alias=?", (a,)).fetchone()
            if row:
                return row[0]
        return self.find({"title": value}) if len(value) > 20 else None

    # ---------------------------------------------------------------------------------------------- write
    def upsert(self, rec: dict, source: str, tag: str = "", run: str = "") -> tuple[int, bool]:
        """Insert or merge ``rec``; record the sighting. Returns ``(pid, created)``."""
        r = clean_record(rec)
        if not r.get("title") and not aliases_of(r):
            raise ValueError("record has neither a title nor an identifier")
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self.lock, self.db:
            pid = self.find(r)
            created = pid is None
            if created:
                cols = {k: _db_value(r.get(k)) for k in FIELDS}
                cols.update(ntitle=normalize_title(r.get("title", "")), added=now, updated=now,
                            first_author=surname(r["authors"][0]) if r.get("authors") else "")
                keys = ", ".join(cols)
                cur = self.db.execute(f"INSERT INTO papers ({keys}) VALUES ({', '.join('?' * len(cols))})",
                                      list(cols.values()))
                pid = cur.lastrowid
                if cols["ntitle"]:
                    self.db.execute("INSERT INTO blocks VALUES (?, ?)", (title_block(cols["ntitle"]), pid))
            else:
                row = dict(self.db.execute("SELECT * FROM papers WHERE pid=?", (pid,)).fetchone())
                updates: dict[str, Any] = {}
                for k in FIELDS:
                    new = r.get(k)
                    if new in (None, "", []):
                        continue
                    if k == "cited_by":
                        if (row[k] or 0) < int(new):
                            updates[k] = int(new)
                    elif k == "abstract":
                        if len(str(new)) > len(row[k] or ""):
                            updates[k] = new
                    elif not row[k]:
                        updates[k] = _db_value(new)
                if updates.get("title"):
                    updates["ntitle"] = normalize_title(updates["title"])
                if updates.get("authors") and not row["first_author"]:
                    updates["first_author"] = surname(r["authors"][0])
                if updates:
                    updates["updated"] = now
                    sets = ", ".join(f"{k}=?" for k in updates)
                    self.db.execute(f"UPDATE papers SET {sets} WHERE pid=?", [*updates.values(), pid])
            for a in aliases_of(r):
                self.db.execute("INSERT OR IGNORE INTO aliases VALUES (?, ?)", (a, pid))
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?, ?, ?, ?)", (pid, source, tag, run, now))
        assert pid is not None
        return pid, created

    def signal(self, pid: int, kind: str, value: float, url: str = "") -> None:
        """Record attention a paper got (``hn_points``, ``bsky_likes``, ``hf_upvotes``, ``hf_downloads``, ...);
        the latest value per (paper, kind, url) is kept."""
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO signals VALUES (?, ?, ?, ?, ?)",
                            (pid, kind, float(value or 0), url, time.strftime("%Y-%m-%dT%H:%M:%S")))

    def signals(self, pid: int) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT kind, value, url, at FROM signals WHERE pid=? ORDER BY kind",
                                                  (pid,))]

    def tag(self, pid: int, source: str, tag: str, run: str = "") -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR IGNORE INTO seen VALUES (?, ?, ?, ?, ?)",
                            (pid, source, tag, run, time.strftime("%Y-%m-%dT%H:%M:%S")))

    # ----------------------------------------------------------------------------------------------- read
    def get(self, pid: int) -> dict | None:
        row = self.db.execute("SELECT * FROM papers WHERE pid=?", (pid,)).fetchone()
        return _row(row) if row else None

    def get_many(self, ids: list[str]) -> list[dict]:
        """Papers for ids in any form (arXiv id, DOI, URL, ``pid:N``), in order; unknown ids are skipped."""
        rows = (self.get(pid) for pid in (self.resolve(i) for i in ids) if pid is not None)
        return [r for r in rows if r]

    def sightings(self, pid: int) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT source, tag, run, at FROM seen WHERE pid=? ORDER BY at",
                                                  (pid,))]

    def papers(self, *, tag: str = "", source: str = "", query: str = "", year_from: int = 0, year_to: int = 0,
               limit: int = 0, order: str = "cited") -> list[dict]:
        sql, args = "SELECT * FROM papers p WHERE 1=1", list[object]()
        if tag:
            sql += " AND pid IN (SELECT pid FROM seen WHERE tag=? OR tag LIKE ?)"
            args += [tag, f"{tag}/%"]
        if source:
            sql += " AND pid IN (SELECT pid FROM seen WHERE source=? OR source LIKE ?)"
            args += [source, f"{source}:%"]
        if query:
            sql += " AND (ntitle LIKE ? OR lower(abstract) LIKE ?)"
            args += [f"%{normalize_title(query)}%", f"%{query.lower()}%"]
        if year_from:
            sql += " AND year >= ?"
            args.append(year_from)
        if year_to:
            sql += " AND year <= ?"
            args.append(year_to)
        sql += {"cited": " ORDER BY coalesce(cited_by, 0) DESC, year DESC", "new": " ORDER BY date DESC, year DESC",
                "added": " ORDER BY added DESC"}.get(order, "")
        if limit:
            sql += f" LIMIT {int(limit)}"
        return [_row(r) for r in self.db.execute(sql, args)]

    def tags(self, pid: int) -> list[str]:
        return sorted({r[0] for r in self.db.execute("SELECT tag FROM seen WHERE pid=? AND tag!=''", (pid,))})

    def stats(self) -> dict:
        q = self.db.execute
        return {
            "papers": q("SELECT count(*) FROM papers").fetchone()[0],
            "with_abstract": q("SELECT count(*) FROM papers WHERE length(abstract) > 50").fetchone()[0],
            "with_arxiv": q("SELECT count(*) FROM papers WHERE arxiv != ''").fetchone()[0],
            "with_doi": q("SELECT count(*) FROM papers WHERE doi != ''").fetchone()[0],
            "by_source": {r[0]: r[1] for r in q("SELECT substr(source, 1, instr(source || ':', ':') - 1) s, "
                                                 "count(DISTINCT pid) FROM seen GROUP BY s ORDER BY 2 DESC")},
            "tags": q("SELECT count(DISTINCT tag) FROM seen WHERE tag != ''").fetchone()[0],
        }

    def iter_all(self) -> Iterable[dict]:
        for r in self.db.execute("SELECT * FROM papers"):
            yield _row(r)


def _db_value(v):
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return v


def _row(row: sqlite3.Row) -> dict:
    d = dict(row)
    for k in ("authors", "code"):
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, json.JSONDecodeError):
                pass
    d["id"] = public_id(d)
    return d
