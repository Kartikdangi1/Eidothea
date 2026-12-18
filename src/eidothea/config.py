"""Every setting Eidothea reads from the environment, in one place.

All configuration is environment variables, so nothing secret is ever written to the repository or
to a config file. ``eidothea doctor`` lists which of them are set (never their values) and what each
one unlocks. Modules read settings through ``get`` and the helpers below, not ``os.environ``.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Setting:
    name: str
    group: str
    about: str
    secret: bool = False
    default: str = ""


SETTINGS: tuple[Setting, ...] = (
    Setting("EIDOTHEA_DATA", "paths", "data directory: paper store, caches, scans, full texts", default="data"),
    Setting("EIDOTHEA_HTTP_CACHE", "paths", "0 turns off the response cache (stable lookups are reused for a day)",
            default="1"),
    Setting("EIDOTHEA_CONTACT", "identity", "email or URL in the User-Agent; Unpaywall and Crossref's "
            "polite pool need an email"),
    Setting("OPENALEX_API_KEY", "keys", "OpenAlex: cursor paging past 10,000 results", secret=True),
    Setting("S2_API_KEY", "keys", "Semantic Scholar: steady 1 request/s, S2ORC full texts", secret=True),
    Setting("SERPAPI_KEY", "keys", "Google Scholar results through SerpAPI (discover --sources scholar)",
            secret=True),
    Setting("IEEE_API_KEY", "keys", "IEEE Xplore: search and abstracts of IEEE papers (discover --sources ieee, enrich)",
            secret=True),
    Setting("SPRINGER_API_KEY", "keys", "Springer Nature: search and abstracts (discover --sources springer, enrich)",
            secret=True),
    Setting("CORE_API_KEY", "keys", "CORE open-access full texts", secret=True),
    Setting("GITHUB_TOKEN", "keys", "GitHub search for authors' repositories (find-free); higher rate limit",
            secret=True),
    Setting("OPENREVIEW_USERNAME", "keys", "OpenReview login for fetch-openreview (optional)"),
    Setting("OPENREVIEW_PASSWORD", "keys", "OpenReview login for fetch-openreview (optional)", secret=True),
    Setting("OPENREVIEW_TOKEN", "keys", "OpenReview token instead of a login (optional)", secret=True),
    Setting("ZOTERO_API_KEY", "keys", "Zotero: eidothea cite --zotero", secret=True),
    Setting("ZOTERO_USER_ID", "keys", "Zotero user library for eidothea cite --zotero"),
    Setting("ZOTERO_GROUP_ID", "keys", "Zotero group library instead of the user library"),
    Setting("EIDOTHEA_LLM_URL", "summaries", "OpenAI-compatible model server for summaries"),
    Setting("EIDOTHEA_LLM_MODEL", "summaries", "model name on that server"),
    Setting("EIDOTHEA_LLM_KEY", "summaries", "key for that server", secret=True),
    Setting("EIDOTHEA_EMBED_MODEL", "semantic", "sentence-embedding model for eidothea semantic",
            default="BAAI/bge-small-en-v1.5"),
    Setting("EIDOTHEA_GROBID_URL", "full text", "GROBID server for PDF parsing (better than the built-in parser)"),
    Setting("EIDOTHEA_S2ORC_DIR", "full text", "directory of downloaded S2ORC shards"),
    Setting("EIDOTHEA_LOCAL_FULLTEXT", "full text", "your own PDF/TeX folders, separated by the path separator"),
)
_BY_NAME = {s.name: s for s in SETTINGS}


def get(name: str, default: str | None = None) -> str:
    """The value of a setting, stripped; its default (or ``default``) when unset."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if default is not None:
        return default
    s = _BY_NAME.get(name)
    return s.default if s else ""


def has(name: str) -> bool:
    return bool(os.environ.get(name, "").strip())


def contact_email() -> str:
    """The email in ``EIDOTHEA_CONTACT``, if it holds one."""
    m = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", get("EIDOTHEA_CONTACT"))
    return m.group(0) if m else ""


def s2_headers() -> dict[str, str]:
    """Semantic Scholar request headers (the API key, when there is one)."""
    return {"x-api-key": get("S2_API_KEY")} if has("S2_API_KEY") else {}


def status() -> list[dict]:
    """Every setting with whether it is set; values are shown only for non-secret ones."""
    out = []
    for s in SETTINGS:
        on = has(s.name)
        out.append({"name": s.name, "group": s.group, "set": on, "about": s.about,
                    "value": (get(s.name) if not s.secret else "") if on else s.default})
    return out
