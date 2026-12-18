"""Polite HTTP for every data source: one pace per host, retries, and thread safety.

Each host gets its own minimum gap between requests (``HOST_GAPS``), so a run can work on many papers
in parallel threads while every host still sees requests at the rate it asks for: arXiv one every
3 s, NCBI three a second, and so on. Requests go through the system ``curl``. Headers (API keys
included) are passed to curl on stdin, never on its command line, so keys do not show up in the
process list.

Set ``EIDOTHEA_CONTACT`` (an email or URL) to add a contact to the User-Agent; several APIs give
identified clients a faster, more reliable service.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from dataclasses import dataclass

from eidothea import __version__

# Minimum seconds between requests to one host. Anything not listed gets DEFAULT_GAP.
HOST_GAPS = {
    "export.arxiv.org": 3.5,          # arXiv API: one request every 3 s
    "arxiv.org": 3.0,                 # arXiv HTML, e-print and PDF pages
    "api.semanticscholar.org": 1.0,   # 1/s with a key; without one, expect 429s and back-off
    "pmc.ncbi.nlm.nih.gov": 0.34,     # NCBI: three requests a second without an API key
    "www.ebi.ac.uk": 0.2,
    "api.unpaywall.org": 0.1,
    "api.core.ac.uk": 1.0,
    "api.biorxiv.org": 1.0,
    "api.crossref.org": 0.1,
}
DEFAULT_GAP = 1.0
RETRY_STATUS = {0, 408, 425, 429, 500, 502, 503, 504}


def user_agent() -> str:
    contact = os.environ.get("EIDOTHEA_CONTACT", "").strip()
    return f"eidothea/{__version__} (literature mapping{'; ' + contact if contact else ''})"


class _Host:
    def __init__(self, gap: float) -> None:
        self.gap = gap
        self.lock = threading.Lock()
        self.next_slot = 0.0

    def wait(self) -> None:
        """Reserve the next free slot under the lock, then sleep outside it, so threads queue fairly."""
        with self.lock:
            now = time.monotonic()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.gap
        if slot > now:
            time.sleep(slot - now)


_hosts: dict[str, _Host] = {}
_hosts_lock = threading.Lock()


def host_of(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or ""


def _host(name: str, gap: float | None) -> _Host:
    with _hosts_lock:
        h = _hosts.get(name)
        if h is None:
            h = _hosts[name] = _Host(HOST_GAPS.get(name, DEFAULT_GAP) if gap is None else gap)
        elif gap is not None:
            h.gap = gap
        return h


@dataclass
class Response:
    status: int
    body: bytes
    url: str

    @property
    def ok(self) -> bool:
        return self.status == 200

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")


def request(url: str, *, method: str = "GET", headers: dict[str, str] | None = None, data: bytes | None = None,
            timeout: float = 120, attempts: int = 6, gap: float | None = None, quiet: bool = False) -> Response:
    """Paced request with retries on 429, 5xx and network errors. Returns the last response (any status)."""
    host = _host(host_of(url), gap)
    hdrs = {"User-Agent": user_agent(), **(headers or {})}
    header_lines = "".join(f"{k}: {v}\n" for k, v in hdrs.items())
    resp = Response(0, b"", url)
    for attempt in range(1, attempts + 1):
        host.wait()
        cmd = ["curl", "-sS", "-L", "--max-time", str(timeout), "-X", method, "-H", "@-",
               "-w", "\n__HTTP__%{http_code}"]
        tmp = None
        if data is not None:
            tmp = tempfile.NamedTemporaryFile(delete=False)
            tmp.write(data)
            tmp.close()
            cmd += ["--data-binary", f"@{tmp.name}"]
        try:
            p = subprocess.run([*cmd, url], input=header_lines.encode(), capture_output=True,
                               timeout=timeout + 20, check=False)
            body, _, code = p.stdout.rpartition(b"\n__HTTP__")
            status = int(code.strip() or 0)
        except subprocess.TimeoutExpired:
            body, status = b"", 0
        finally:
            if tmp:
                os.unlink(tmp.name)
        resp = Response(status, body, url)
        if status not in RETRY_STATUS or attempt == attempts:
            return resp
        pause = min(10.0 * 2 ** (attempt - 1), 180.0)
        if not quiet:
            print(f"  {host_of(url)}: http {status or 'error'}; retrying in {pause:.0f}s ({attempt}/{attempts})",
                  file=sys.stderr, flush=True)
        time.sleep(pause)
    return resp


def get(url: str, **kw) -> Response:
    return request(url, **kw)
