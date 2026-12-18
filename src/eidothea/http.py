"""Polite HTTP for every data source: one pace per host, retries, and thread safety.

Each host gets its own minimum gap between requests (``HOST_GAPS``), so a run can work on many papers
in parallel threads while every host still sees requests at the rate it asks for: arXiv one every
3 s, NCBI three a second, and so on. Requests go through the system ``curl``. Headers (API keys
included) are passed to curl on stdin, never on its command line, so keys do not show up in the
process list.

Set ``EIDOTHEA_CONTACT`` (an email or URL) to add a contact to the User-Agent; several APIs give
identified clients a faster, more reliable service. A ``Retry-After`` header is honoured. Every module
that talks to the network goes through here; the only exceptions are uploads to a local GROBID
server, the resumable S2ORC dataset download and calls to a local model server.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass

from eidothea import __version__, config

# Minimum seconds between requests, keyed by host or host + path prefix (the longest match wins).
# arXiv (https://info.arxiv.org/help/bulk_data.html, /help/api/tou.html): automated access goes to
# export.arxiv.org; its APIs allow one request every 3 s on a single connection; content (HTML, PDF,
# source) may be harvested in "bursts at 4 requests per second with a 1 second sleep" (about 2/s).
# arxiv.org itself asks robots for a 15 s crawl-delay, so Eidothea does not fetch from it.
HOST_GAPS = {
    "export.arxiv.org/api": 3.0,      # arXiv API (search, lookups): exclusive, see EXCLUSIVE
    "export.arxiv.org/oai2": 3.0,     # arXiv OAI-PMH: exclusive
    "export.arxiv.org": 0.5,          # arXiv content: HTML, PDF, LaTeX source
    "arxiv.org": 15.0,                # robots.txt crawl-delay; use export.arxiv.org instead
    "api.semanticscholar.org": 1.0,   # 1/s with a key; without one, expect 429s and back-off
    "api.openalex.org": 0.15,         # OpenAlex allows 10 requests a second; stay a little under
    "pmc.ncbi.nlm.nih.gov": 0.34,     # NCBI: three requests a second without an API key
    "www.ebi.ac.uk": 0.2,
    "api.unpaywall.org": 0.1,
    "api.core.ac.uk": 1.0,
    "api.biorxiv.org": 1.0,
    "api.crossref.org": 0.1,
    "api.github.com/search": 6.5,     # GitHub search without a token: 10 requests a minute
    "api.github.com": 1.0,
    # static proceedings sites behind CDNs, no crawl-delay in robots.txt (checked 2026-12): 4 pages a second
    "proceedings.mlr.press": 0.25,
    "openaccess.thecvf.com": 0.25,
    "papers.nips.cc": 0.25,
    "proceedings.neurips.cc": 0.25,
    "aclanthology.org": 0.25,
    "www.roboticsproceedings.org": 0.25,
    "jmlr.org": 0.25,
    "papers.miccai.org": 0.25,
    # feeds (eidothea feeds)
    "rss.arxiv.org": 1.0,
    "huggingface.co": 0.3,
    "ieeexplore.ieee.org": 1.0,
    "www.nature.com": 1.0,
    "www.science.org": 1.0,
    "rss.sciencedirect.com": 1.0,
    "oaipmh.arxiv.org": 3.0,          # arXiv OAI-PMH (bulk metadata): exclusive
}
DEFAULT_GAP = 1.0
# Pacing keys where only one request may be in flight at a time; the gap counts from the end of the last one.
EXCLUSIVE = {"export.arxiv.org/api", "export.arxiv.org/oai2", "oaipmh.arxiv.org"}
RETRY_STATUS = {0, 408, 425, 429, 500, 502, 503, 504}


def user_agent() -> str:
    contact = config.get("EIDOTHEA_CONTACT")
    return f"eidothea/{__version__} (literature mapping{'; ' + contact if contact else ''})"


class _Host:
    def __init__(self, gap: float, exclusive: bool = False) -> None:
        self.gap = gap
        self.lock = threading.Lock()
        self.next_slot = 0.0
        self.exclusive = threading.Lock() if exclusive else None

    def wait(self) -> None:
        """Reserve the next free slot under the lock, then sleep outside it, so threads queue fairly."""
        with self.lock:
            now = time.monotonic()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.gap
        if slot > now:
            time.sleep(slot - now)

    def __enter__(self):
        if self.exclusive:
            self.exclusive.acquire()
        self.wait()
        return self

    def __exit__(self, *exc):
        if self.exclusive:
            with self.lock:   # the next request may start `gap` seconds after this one ended
                self.next_slot = max(self.next_slot, time.monotonic() + self.gap)
            self.exclusive.release()


_hosts: dict[str, _Host] = {}
_hosts_lock = threading.Lock()


def host_of(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or ""


def pace_key(url: str) -> str:
    """The HOST_GAPS key for ``url``: the longest ``host/path`` prefix listed, else the host."""
    parts = urllib.parse.urlsplit(url)
    full = f"{parts.hostname or ''}{parts.path}"
    keys = [k for k in HOST_GAPS if "/" in k and (full == k or full.startswith(k + "/"))]
    return max(keys, key=len) if keys else parts.hostname or ""


def _host(name: str, gap: float | None) -> _Host:
    with _hosts_lock:
        h = _hosts.get(name)
        if h is None:
            h = _hosts[name] = _Host(HOST_GAPS.get(name, DEFAULT_GAP) if gap is None else gap,
                                     exclusive=name in EXCLUSIVE)
        elif gap is not None:
            h.gap = gap
        return h


@dataclass
class Response:
    status: int
    body: bytes
    url: str
    retry_after: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == 200

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.body)

    def raise_for_status(self) -> Response:
        if not self.ok:
            raise HttpError(self.status, self.url)
        return self


class HttpError(RuntimeError):
    """A request that ended with a status other than 200 after its retries."""

    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"http {status or 'error'}: {url[:150]}")
        self.status, self.url = status, url


def _cache_path(url: str, headers: dict[str, str]):
    import hashlib

    from eidothea.paths import data_dir
    key = hashlib.sha256((url + "\n" + "\n".join(f"{k}:{v}" for k, v in sorted(headers.items()))).encode()).hexdigest()
    return data_dir() / "cache" / "http" / key[:2] / key


def request(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, data: bytes | None = None,
            timeout: float = 120, attempts: int = 6, gap: float | None = None, quiet: bool = False,
            cache: float = 0) -> Response:
    """Paced request with retries on 429, 5xx and network errors. Returns the last response (any status).

    ``cache``: seconds a 200 answer to this GET may be reused from ``$EIDOTHEA_DATA/cache/http`` (0: never;
    ``EIDOTHEA_HTTP_CACHE=0`` turns caching off everywhere). The key covers the URL and the headers."""
    path = None
    if cache and method == "GET" and data is None and config.get("EIDOTHEA_HTTP_CACHE", "1") != "0":
        path = _cache_path(url, headers or {})
        try:
            if time.time() - path.stat().st_mtime < cache:
                return Response(200, path.read_bytes(), url)
        except OSError:
            pass
    resp = _request(url, method=method, headers=headers, data=data, timeout=timeout, attempts=attempts, gap=gap,
                    quiet=quiet)
    if path is not None and resp.ok:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(resp.body)
        os.replace(tmp, path)
    return resp


def _request(url: str, *, method: str, headers: dict[str, str] | None, data: bytes | None, timeout: float,
             attempts: int, gap: float | None, quiet: bool) -> Response:
    host = _host(pace_key(url), gap)
    hdrs = {"User-Agent": user_agent(), **(headers or {})}
    header_lines = "".join(f"{k}: {v}\n" for k, v in hdrs.items())
    resp = Response(0, b"", url)
    for attempt in range(1, attempts + 1):
        cmd = ["curl", "-sS", "-L", "--max-time", str(timeout), "-X", method, "-H", "@-",
               "-w", "\n__HTTP__%{http_code} %header{retry-after}"]
        tmp = None
        if data is not None:
            tmp = tempfile.NamedTemporaryFile(delete=False)
            tmp.write(data)
            tmp.close()
            cmd += ["--data-binary", f"@{tmp.name}"]
        try:
            with host:     # paced; held for the whole request where the host allows one connection only
                p = subprocess.run([*cmd, url], input=header_lines.encode(), capture_output=True,
                                   timeout=timeout + 20, check=False)
            body, _, tail = p.stdout.rpartition(b"\n__HTTP__")
            code, _, after = tail.decode(errors="replace").strip().partition(" ")
            status = int(code) if code.isdigit() else 0
            retry_after = float(after) if after.strip().isdigit() else 0.0
        except subprocess.TimeoutExpired:
            body, status, retry_after = b"", 0, 0.0
        finally:
            if tmp:
                os.unlink(tmp.name)
        resp = Response(status, body, url, retry_after)
        if status not in RETRY_STATUS or attempt == attempts:
            return resp
        pause = max(min(10.0 * 2 ** (attempt - 1), 180.0), min(retry_after + 1, 600.0) if retry_after else 0.0)
        if not quiet:
            print(f"  {host_of(url)}: http {status or 'error'}; retrying in {pause:.0f}s ({attempt}/{attempts})",
                  file=sys.stderr, flush=True)
        time.sleep(pause)
    return resp


def get(url: str, **kw) -> Response:
    return request(url, **kw)


def get_json(url: str, **kw):
    """GET and decode JSON; raises ``HttpError`` unless the answer is 200."""
    return request(url, **kw).raise_for_status().json()


def post_json(url: str, payload, *, headers: dict[str, str] | None = None, **kw):
    """POST ``payload`` as JSON and decode the JSON answer; raises ``HttpError`` unless 200."""
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    return request(url, method="POST", headers=hdrs, data=json.dumps(payload).encode(), **kw).raise_for_status().json()
