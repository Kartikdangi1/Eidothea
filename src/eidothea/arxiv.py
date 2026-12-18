"""A small, polite arXiv API client shared by every probe, downloader and the bibliography builder.

* At least ``GAP`` seconds between requests to arXiv, across the whole process (arXiv asks for one
  request every 3 seconds).
* Requests go through the system ``curl``. Plain ``urllib`` requests were refused with HTTP 406 by
  arXiv's front end more often than ``curl`` from the same machine.
* Non-200 answers (429, 406, 5xx) are retried with growing waits. If a run keeps getting 406 or
  429, stop and try again later or from another network: the block is usually on the network,
  not on the query, and sending more requests does not help.

Set ``EIDOTHEA_CONTACT`` (an email or URL) to add a contact to the User-Agent, as arXiv suggests for
automated clients.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

from eidothea import __version__

API = "https://export.arxiv.org/api/query"
GAP = 3.5
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
      "o": "http://a9.com/-/spec/opensearch/1.1/"}
CODE_RE = re.compile(r"https?://(?:www\.)?(?:github|gitlab|bitbucket|huggingface)\.(?:com|org|io|co)/[^\s)\]}>,\"']+",
                     re.IGNORECASE)
_last = [0.0]


def user_agent() -> str:
    contact = os.environ.get("EIDOTHEA_CONTACT", "").strip()
    return f"eidothea/{__version__} (literature mapping{'; ' + contact if contact else ''})"


def get(url: str, *, timeout: float = 120, attempts: int = 8, gap: float = GAP) -> bytes:
    """GET ``url`` with pacing and retries; return the body of the first 200 answer."""
    for attempt in range(1, attempts + 1):
        wait = gap - (time.monotonic() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.monotonic()
        p = subprocess.run(["curl", "-sS", "-L", "--max-time", str(timeout), "-A", user_agent(),
                            "-w", "\n__HTTP__%{http_code}", url], capture_output=True, timeout=timeout + 20, check=False)
        body, _, code = p.stdout.rpartition(b"\n__HTTP__")
        if code.strip() == b"200":
            return body
        pause = min(20.0 * attempt, 180.0)
        print(f"  http {code.strip().decode() or '0'}; waiting {pause:.0f}s (attempt {attempt}/{attempts})",
              flush=True)
        time.sleep(pause)
    raise RuntimeError("giving up: " + url[:150])


def _text(el: ET.Element | None) -> str:
    return " ".join((el.text or "").split()) if el is not None else ""


def base_id(arxiv_id: str) -> str:
    """``2507.07969v2`` -> ``2507.07969``."""
    return re.sub(r"v\d+$", "", arxiv_id.strip())


def parse(xml: bytes, max_authors: int | None = 6) -> tuple[list[dict], int]:
    """Atom feed -> (records, total results). Records use the same fields as ``harvest-arxiv-oai``."""
    root = ET.fromstring(xml)
    total = int(root.findtext("o:totalResults", default="0", namespaces=NS))
    out = []
    for e in root.findall("a:entry", NS):
        pid = base_id(_text(e.find("a:id", NS)).rsplit("/", 1)[-1])
        authors = [_text(a.find("a:name", NS)) for a in e.findall("a:author", NS)]
        cats = [c.get("term", "") for c in e.findall("a:category", NS)]
        abstract = _text(e.find("a:summary", NS))
        comments = _text(e.find("x:comment", NS))
        out.append({
            "id": pid, "created": _text(e.find("a:published", NS))[:10],
            "updated": _text(e.find("a:updated", NS))[:10], "title": _text(e.find("a:title", NS)),
            "categories": " ".join(cats), "authors": authors[:max_authors], "n_authors": len(authors),
            "comments": comments, "journal_ref": _text(e.find("x:journal_ref", NS)),
            "doi": _text(e.find("x:doi", NS)), "license": "", "abstract": abstract,
            "code": sorted(set(CODE_RE.findall(abstract + " " + comments)))})
    return out, total


def search(query: str, *, start: int = 0, max_results: int = 100, sort_by: str = "relevance",
           sort_order: str = "descending") -> tuple[list[dict], int]:
    params = {"search_query": query, "start": start, "max_results": max_results,
              "sortBy": sort_by, "sortOrder": sort_order}
    return parse(get(f"{API}?{urllib.parse.urlencode(params)}"))


def lookup(ids: list[str]) -> list[dict]:
    """Full records (all authors) for up to a few dozen arXiv ids in one request."""
    url = f"{API}?id_list={','.join(ids)}&max_results={len(ids)}"
    return parse(get(url), max_authors=None)[0]


def slug(title: str, max_len: int = 80) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", title).strip("_").lower()
    return s[:max_len].rstrip("_") or "untitled"


def download_pdf(arxiv_id: str, dest: Path) -> tuple[bool, str]:
    """Save the PDF of ``arxiv_id`` to ``dest``; return (ok, detail)."""
    try:
        data = get(f"https://arxiv.org/pdf/{arxiv_id}", timeout=180, attempts=4)
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if not data.startswith(b"%PDF"):
        return False, "response was not a PDF"
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.rename(dest)
    return True, f"{len(data) / 1024:.0f} KB"
