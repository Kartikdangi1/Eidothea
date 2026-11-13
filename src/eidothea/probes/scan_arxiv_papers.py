"""Scan arXiv for recent papers across this repo's RL/manipulation research
surface — flow-matching/diffusion policies, action chunking (Q-chunking) for
long-horizon sparse-reward tasks, offline-to-online RL with demonstrations
(RLPD-style), the LIBERO benchmark specifically, vision-language-action
foundation models, and human-in-the-loop RL — flagging which ones
self-report a code repo link.

Buckets are grounded in this repo's own data/TRAINING_FINDINGS.md
(the empirical entropy-plateau / demo-seeded LIBERO investigation) and
data/ARCHITECTURE_NOTES.md (the literature cross-reference that
investigation prompted — Q-chunking, ReinFlow/FPO/Flow-Q-Learning, and the
LIBERO-specific Diffusion Policy baseline are already cited there by hand;
this script is how that citation list gets kept current without repeating
one-off WebSearch queries each time). Adapted from a near-identical scanner
built for an unrelated thesis project's own research surface — the
scanning/rate-limiting/caching machinery is domain-agnostic, only BUCKETS
changed.

Not a "Papers with Code" clone: PWC crowdsourced+matched code repos against
papers server-side. This does the cheap version — query arXiv's own API
(free, built for this) and regex the abstract+comment fields for a
github/gitlab/bitbucket URL — see PERFORMANCE NOTES below for a real
client-specific bot-heuristic issue this hit and how it's worked around.
That only catches authors who
link their repo *in the abstract metadata*; a paper with no match here may
still have code linked only in the PDF body. Treat "no link found" as
"unconfirmed", not "no code".

BUCKETS below is the keyword surface — extend it as this project's own
research questions change, rather than treating it as fixed.

PERFORMANCE NOTES (read before tweaking constants):
  - arXiv's own etiquette is <=1 request / 3s, GLOBALLY, not per bucket.
    That is a hard external constraint — going faster than that risks a
    temporary block. Buckets are scanned SEQUENTIALLY, not thread-pooled:
    an earlier version of this script ran them concurrently (one thread
    each, all sharing one RateLimiter so *dispatch* still stayed at
    1/min_interval_s) — safe in principle, but in this container it
    produced near-simultaneous TCP connection setup from several threads
    and arXiv (or the outbound proxy in front of it) returned HTTP 406 on
    every single request for the whole run.
  - **The sequential-scan fix above is still correct to keep, but is NOT a
    confirmed fix for the 406 — a correction to this note's own earlier
    claim.** The first version of this note said replaying the exact
    failing URL standalone got a clean 200, "confirming" the query itself
    was fine and concurrency was the whole story. Retested properly on a
    later date (2026-09-22, second session): a single isolated request
    with NO prior traffic this run succeeded (200, real data) twice, then
    a fully SEQUENTIAL scan run (no concurrency at all, correctly paced at
    3s/request) got HTTP 406 on its very first live bucket request, and a
    replay of that exact same URL standalone — the same test that
    supposedly "confirmed" the fix earlier — also got 406 this time. So
    concurrency is not the whole mechanism: whatever triggers the 406 can
    happen with zero concurrency and correct pacing. Response headers each
    time (`Via: 1.1 varnish, 1.1 varnish`, multiple `X-Served-By: cache-*`
    nodes, `X-Cache: MISS`) show this is a real CDN/WAF layer in front of
    arxiv.org actually evaluating each request fresh, not a cached/local
    error — consistent with an IP-reputation or bot-heuristic block on
    whatever egress IP this environment's outbound proxy presents, which
    would explain why it can pass, then fail, then (presumably) pass again
    over time independent of this script's own behaviour. Unresolved: no
    reliable trigger has been isolated (tried varying query complexity,
    presence of `sortBy`/`sortOrder`, presence of a `submittedDate` range —
    all failed once the block was active, including the trivial query that
    had just succeeded).
  - **RESOLVED, same day, third session: the block is client-specific, not
    IP-specific — switching HTTP transport from `urllib.request` to a
    `curl` subprocess fixes it.** A web search turned up several unrelated
    projects hitting the identical symptom against export.arxiv.org
    (bare Python urllib getting 406'd while curl/requests succeed on the
    same URL) — verified directly here rather than trusted secondhand:
    with the 406 block still fully active (a bare urllib request failed
    seconds beforehand), a `curl` request to the *exact same URL*, same
    moment, same network path, succeeded with a clean 200 and real data —
    proven against both a trivial query and the actual failing complex
    bucket query (50 real `<entry>` results back). So the earlier
    "IP-reputation, egress-IP-dependent" theory was half right (it does
    vary over time/session) and half wrong (it isn't really about the IP —
    curl and urllib share the same proxy, same egress, at the same moment,
    and only one of them gets blocked). curl's response headers showed
    `server: Google Frontend` and an HTTP/2 negotiation; urllib's failures
    never showed either. Most likely mechanism: arXiv's Fastly front end's
    load-shedding/bot heuristic is fussier about an HTTP/1.1 client with a
    minimal header set (exactly what bare urllib.request sends — no
    `Accept`, no `Accept-Encoding`) than about a curl-like client
    (HTTP/2, fuller default headers) — not fully isolated *which* of those
    two factors matters, but not necessary to know which, since shelling
    out to curl fixes it either way. `_fetch_page`/`download_pdf` now use
    a small `_curl_get` helper (subprocess, not a new Python package) in
    place of `urllib.request.urlopen`. If this ever recurs even with curl:
    the diagnostic path above (isolated single request, then the exact
    failing URL standalone) is still the right first move, not assuming
    it's the same cause again.
  - **RECURRED, 2026-09-23, a later session in a fresh container: curl is
    also 406'd now, and it is NOT a header/protocol issue this time —
    followed this note's own advice above rather than assuming the same
    fix still applies.** Isolated single request via this script's own
    `curl` invocation: 406. Forcing `--http1.1` instead of the default
    HTTP/2: still 406. A full browser User-Agent instead of this script's
    own: still 406. No User-Agent at all: still 406. So this recurrence is
    not the urllib-vs-curl header-richness mechanism the entry above
    diagnosed — something upstream of client headers entirely. The one
    clean signal found: plain `https://arxiv.org/abs/<id>` (the human-%
    facing site, not the `export.arxiv.org/api/query` endpoint) returned a
    normal 200 via the exact same curl/proxy path at the same time the API
    endpoint 406'd, and Claude Code's own `WebFetch` tool (which does not
    run through this container's own outbound proxy/egress — routed
    through separate infrastructure instead) successfully fetched the same
    `export.arxiv.org/api/query` URL that curl in this container could not.
    That localizes the block to this specific container's egress path
    reaching specifically the API subdomain, most likely an IP-reputation
    block on a shared/rotating proxy egress IP rather than anything this
    script's request shape controls — consistent with the very first
    entry's "IP-reputation... egress IP" theory, which the curl fix above
    had seemingly ruled out but only for that session's specific egress IP
    at that specific time. **Practical effect: no further client-side
    transport change is likely to fix this reliably, since the working
    control (plain arxiv.org) and the broken target (export.arxiv.org/api)
    share the same client, headers, and protocol in this same container —
    only the hostname differs.** Workaround used this session: `WebFetch`
    directly (from the agent turn, not this standalone script) for the
    handful of queries actually needed, accepting its "summarized by a
    small model" caveat for discovery and independently re-reading the
    primary source (the actual arXiv abstract page or PDF) for any paper
    that made a final shortlist. Not fixed in this script itself — there
    is no way for a plain subprocess in this container to route a request
    through whatever infrastructure `WebFetch` uses instead.
  - PAGE_SIZE is bumped 100 -> 1000 (arXiv supports up to ~2000). Fewer
    pages per bucket = fewer mandatory 3s waits = the single biggest lever
    here, since total wall time is dominated by (num_requests - 1) * 3s.
  - Incremental caching (--cache-file) remembers every arxiv_id seen on a
    prior run per bucket. Since arXiv results are sorted by submittedDate
    descending, a rerun can stop paging a bucket the moment it hits an
    already-seen id — first-run cost is unchanged, but every rerun after
    that is close to instant instead of rescanning everything.

Usage:
  python scan_arxiv_papers.py [--days 730] [--out-dir DIR]
                               [--page-size 1000] [--min-interval 3.0]
                               [--cache-file scripts/research/out/seen_ids.json]
                               [--no-cache]
"""

from __future__ import annotations

import argparse
import datetime
import io
import json
import pathlib
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass, field

# Windows consoles default stdout to the system codepage (cp1252), which
# can't print characters like Greek letters that show up in paper titles.
# Wrap stdout in a UTF-8 writer so print() never crashes on those.
if sys.platform == "win32" and hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# Stdlib only — no aiohttp/requests as a *library* dependency. Newer aiohttp
# releases (>=3.13) dropped Python 3.9 support and crash on import there;
# threads + a shared RateLimiter give the same "interleave buckets behind one
# rate limit" behavior without any extra dependency or version-compatibility
# risk. HTTP transport itself shells out to the system `curl` binary rather
# than urllib.request — see the PERFORMANCE NOTES above for why (urllib gets
# 406'd by arXiv's front end in this environment; curl doesn't, verified
# directly). That's a subprocess call, not a Python package, so it doesn't
# reintroduce the aiohttp/requests dependency problem this note is about.

TRANSIENT_ERRORS = (
    subprocess.CalledProcessError,  # non-2xx HTTP status (curl -f) or curl itself failing
    subprocess.TimeoutExpired,
)

USER_AGENT = "eidothea/0.1 (literature mapping; set EIDOTHEA_CONTACT)"

ATOM_NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
OS_NS = {"os": "http://a9.com/-/spec/opensearch/1.1/"}
# https, not http: some network paths only tunnel TLS (CONNECT) traffic for
# outbound requests, so a plain-http endpoint can fail outright there. arXiv
# serves the same API over https, so there's no reason to risk the http path.
API_URL = "https://export.arxiv.org/api/query"

# Defaults — all overridable from the CLI, see argparse block in main().
DEFAULT_PAGE_SIZE = 1000  # was 100. arXiv tolerates up to ~2000; 1000 is a safe max.
DEFAULT_MIN_INTERVAL_S = 3.0  # arXiv etiquette floor — do not go below this.
MAX_PAGES_PER_BUCKET = 50  # 50 * 1000 = 50000 papers/bucket safety ceiling
FETCH_RETRIES = 4  # arXiv occasionally drops the connection mid-scan; backoff and retry
RETRY_BACKOFF_S = 3.0
REQUEST_TIMEOUT_S = 30

CODE_URL_RE = re.compile(
    r"https?://(?:www\.)?(?:github|gitlab|bitbucket)\.(?:com|org|io)/[^\s)\]}>,\"']+",
    re.IGNORECASE,
)

BUCKETS = {
    # Directly prompted by TRAINING_FINDINGS.md's own diagnosis (2026-09-22):
    # four demo-seeded LIBERO runs all showed a directionally-correct but
    # imprecise actor. xarmony/agents/flow.py already implements this
    # design space (policy_class=flow) and cites ReinFlow/FQL/RL-100 by
    # name in its own docstring — this bucket tracks that literature as it
    # develops, not just the snapshot ARCHITECTURE_NOTES.md already has.
    "flow_matching_diffusion_policies_manipulation": (
        '((abs:"flow matching" OR abs:"diffusion policy" OR abs:"rectified flow") '
        'AND (abs:"robot" OR abs:"manipulation" OR abs:"robotic") '
        'AND (abs:"policy" OR abs:"imitation learning" OR abs:"reinforcement learning"))'
    ),
    # Q-chunking (Li, Zhou, Levine, arXiv:2507.07969) is cited directly in
    # flow.py's docstring and ARCHITECTURE_NOTES.md as the fix for this
    # repo's own diagnosed long-horizon-precision bottleneck. Config.action_chunk
    # already implements it; never set above 1 on any LIBERO run before
    # 2026-09-22. This bucket watches the fast-moving action-chunking-for-RL
    # subfield the ARCHITECTURE_NOTES.md search turned up (AQC, Q-LAC, CGQ).
    "action_chunking_qchunking_long_horizon_rl": (
        '((abs:"action chunking" OR abs:"Q-chunking" OR abs:"action chunk") '
        'AND (abs:"reinforcement learning" OR abs:"long-horizon" OR abs:"sparse reward"))'
    ),
    # This repo's own core training recipe (xarmony/buffers/replay_buffer.py's
    # sample_mixed, demo_fraction — modeled on RLPD, "Efficient Online RL with
    # Offline Data"). TRAINING_FINDINGS.md's entropy-plateau /
    # wsrl-negative-interaction sections are this project's own empirical
    # findings about exactly this recipe's failure modes; this bucket tracks
    # whether published work has since found better recipes for the same
    # demo-seeded online RL setting.
    "offline_online_rl_demo_seeded_sparse_reward": (
        '((abs:"RLPD" OR abs:"offline-to-online" OR abs:"demonstration-guided") '
        'AND (abs:"reinforcement learning" OR abs:"sample efficient") '
        'AND (abs:"sparse reward" OR abs:"manipulation" OR abs:"robot"))'
    ),
    # The exact benchmark this repo's own env_backend="libero" runs against
    # (benchmarks/libero/). Tracks new LIBERO results/leaderboard entries
    # directly, not just the one Diffusion Policy number already cited in
    # ARCHITECTURE_NOTES.md.
    "libero_benchmark_manipulation_methods": (
        '(abs:"LIBERO" AND (abs:"benchmark" OR abs:"manipulation" OR abs:"policy" '
        'OR abs:"imitation learning" OR abs:"reinforcement learning"))'
    ),
    # The broader SOTA context ARCHITECTURE_NOTES.md's search surfaced
    # (DiffusionVLA, OpenVLA-class models) even though this repo's own
    # narrow-task, state/small-image-obs setup doesn't currently use a
    # foundation-model-scale policy — worth tracking as a longer-horizon
    # option, not a near-term architecture change.
    "vision_language_action_foundation_models": (
        '((abs:"vision-language-action" OR abs:"VLA model" OR abs:"robot foundation model") '
        'AND (abs:"manipulation" OR abs:"policy" OR abs:"generalist"))'
    ),
    # This project's own foundational method (HIL-SERL — human interventions
    # routed to a demo buffer, scripted or real). scripted_demos.py /
    # AutoInterventionController / the auto_intervention module are this
    # repo's own implementation of ideas from this literature; tracks it
    # directly rather than assuming the original HIL-SERL recipe is still
    # the state of the art for expert-gated online RL.
    "hil_rl_human_intervention_expert_gated": (
        '((abs:"human-in-the-loop" OR abs:"human intervention" OR abs:"expert intervention") '
        'AND (abs:"reinforcement learning" OR abs:"robot") '
        'AND (abs:"policy" OR abs:"manipulation" OR abs:"sample efficient"))'
    ),
    # 2026-09-23, requested directly: this repo's networks are small JAX
    # MLPs/CNNs trained and deployed CPU-only (no GPU anywhere in this
    # project's own stack) — quantization here is about faster CPU inference
    # and a smaller on-disk checkpoint, not the LLM weight-quantization
    # literature the bare term "quantization" mostly returns on arXiv.
    # Scoped explicitly to RL/control/robotics quantization, not general or
    # LLM-focused work, to keep the bucket's signal-to-noise usable.
    "quantization_efficient_rl_policy_inference": (
        '((abs:"quantization" OR abs:"quantized" OR abs:"low-bit") '
        'AND (abs:"reinforcement learning" OR abs:"policy network" OR abs:"robot" '
        'OR abs:"control" OR abs:"edge inference") '
        'AND NOT (abs:"large language model" OR abs:"LLM"))'
    ),
    # 2026-09-23, requested directly ("the way of training pipelines"):
    # this repo's own training loop (xarmony/buffers/replay_buffer.py's
    # sample_mixed, the fused-UTD jax.lax.scan path, the actor-learner
    # transport) is itself a training-pipeline design, built without
    # adopting an existing framework wholesale — this bucket tracks
    # infrastructure/recipe-level work (data pipeline design, curriculum
    # or staged training schedules, update-to-data ratio scheduling) as
    # distinct from "offline_online_rl_demo_seeded_sparse_reward" above,
    # which is about the algorithmic recipe rather than the pipeline
    # architecture that executes it.
    "training_pipeline_infrastructure_efficiency": (
        '((abs:"training pipeline" OR abs:"training infrastructure" OR '
        'abs:"curriculum learning" OR abs:"data pipeline") '
        'AND (abs:"reinforcement learning" OR abs:"robot learning" OR '
        'abs:"sample efficient" OR abs:"manipulation"))'
    ),
    # 2026-09-23, requested directly: this repo's own world-model prototype
    # (agents/world_model.py, TODO.md/semester1_report both report its
    # from-scratch training as "genuinely inconclusive" at the step budget
    # tested) motivates the opposite approach — start from an already-%
    # trained small world model and fine-tune it to this project's tasks,
    # rather than training one from scratch again. Scoped to explicitly
    # small/pretrained/fine-tunable models, not the largest foundation
    # world models (Genie-class), which are not realistically adaptable on
    # this project's CPU-only, laptop-scale compute budget.
    "small_pretrained_world_models_finetuning": (
        '((abs:"world model" AND (abs:"pretrained" OR abs:"pre-trained" OR '
        'abs:"fine-tun" OR abs:"foundation model")) '
        'AND (abs:"robot" OR abs:"manipulation" OR abs:"control"))'
    ),
    # Added 2026-10 for the literature refresh and the humanoid review.
    "skill_chaining_sequential_subtask_policies": (
        '((abs:"skill chaining" OR abs:"skill sequencing" OR abs:"subtask" OR abs:"stage-wise") '
        'AND (abs:"reinforcement learning" OR abs:"policy") '
        'AND (abs:"manipulation" OR abs:"robot"))'
    ),
    "best_of_n_critic_selection_test_time_steering": (
        '((abs:"best-of-N" OR abs:"test-time" OR abs:"value-guided" OR abs:"Q-guided") '
        'AND (abs:"flow" OR abs:"diffusion") AND (abs:"policy" OR abs:"robot"))'
    ),
    "real_world_robot_rl_residual_finetuning": (
        '((abs:"real-world reinforcement learning" OR abs:"residual reinforcement learning" '
        'OR abs:"real-world RL") AND (abs:"robot" OR abs:"manipulation"))'
    ),
    "humanoid_whole_body_control_motion_tracking": (
        '((abs:"humanoid") AND (abs:"whole-body" OR abs:"motion tracking" OR abs:"locomotion") '
        'AND (abs:"reinforcement learning" OR abs:"policy"))'
    ),
    "humanoid_loco_manipulation_manipulation": (
        '((abs:"humanoid") AND (abs:"manipulation" OR abs:"loco-manipulation" '
        'OR abs:"dexterous" OR abs:"bimanual"))'
    ),
    "humanoid_vla_foundation_hierarchical": (
        '((abs:"humanoid") AND (abs:"vision-language-action" OR abs:"foundation model" '
        'OR abs:"hierarchical" OR abs:"VLA"))'
    ),
    "humanoid_teleoperation_data_imitation": (
        '((abs:"humanoid") AND (abs:"teleoperation" OR abs:"imitation learning" '
        'OR abs:"demonstration" OR abs:"egocentric"))'
    ),
    "humanoid_real_world_rl_human_in_the_loop": (
        '((abs:"humanoid") AND (abs:"real-world" OR abs:"human-in-the-loop" '
        'OR abs:"intervention" OR abs:"post-training" OR abs:"fine-tuning") '
        'AND (abs:"reinforcement learning" OR abs:"RL"))'
    ),
    "humanoid_sim_platform_benchmark_sim2real": (
        '((abs:"humanoid") AND (abs:"benchmark" OR abs:"simulation" OR abs:"sim-to-real" '
        'OR abs:"MuJoCo" OR abs:"Isaac"))'
    ),
    "humanoid_flow_diffusion_action_chunk_policy": (
        '((abs:"humanoid") AND (abs:"diffusion" OR abs:"flow matching" OR abs:"action chunk"))'
    ),
}


@dataclass
class Paper:
    arxiv_id: str
    title: str
    published: str
    primary_category: str
    summary: str
    comment: str
    code_links: list[str] = field(default_factory=list)

    @property
    def has_code_signal(self) -> bool:
        return bool(self.code_links)


# ---------------------------------------------------------------------------
# Global rate limiter — shared across every bucket thread so the ACTUAL
# request cadence never exceeds 1 / min_interval_s regardless of how many
# buckets are "in flight" at once. This is what makes concurrency safe here:
# concurrency changes *scheduling*, this object enforces the *pace*.
# ---------------------------------------------------------------------------
class RateLimiter:
    def __init__(self, min_interval_s: float):
        self.min_interval = min_interval_s
        self._lock = threading.Lock()
        self._last_call = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_call = time.monotonic()


def _text(entry: ET.Element, tag: str, ns: str = "a") -> str:
    el = entry.find(f"{ns}:{tag}", ATOM_NS)
    return (el.text or "").strip() if el is not None else ""


def _parse_entry(entry: ET.Element) -> Paper:
    raw_id = _text(entry, "id")
    arxiv_id = raw_id.rsplit("/", 1)[-1]
    summary = _text(entry, "summary")
    comment = _text(entry, "comment", ns="arxiv")
    links = sorted(set(CODE_URL_RE.findall(summary + " " + comment)))
    cat_el = entry.find("arxiv:primary_category", ATOM_NS)
    primary_category = cat_el.get("term", "") if cat_el is not None else ""
    return Paper(
        arxiv_id=arxiv_id,
        title=" ".join(_text(entry, "title").split()),
        published=_text(entry, "published")[:10],
        primary_category=primary_category,
        summary=summary,
        comment=comment,
        code_links=links,
    )


def _curl_get(url: str, timeout_s: float, user_agent: str = USER_AGENT) -> bytes:
    """Fetch ``url`` via a ``curl`` subprocess rather than ``urllib.request``.

    Verified directly (2026-09-22, see PERFORMANCE NOTES above): arXiv's
    Fastly front end returns HTTP 406 to bare urllib.request requests in
    this environment — reproducibly, including on the exact same URL at the
    exact same moment an identical curl request succeeds with a 200 and
    real data. curl negotiates HTTP/2 and sends a fuller default header set
    than urllib does (``Accept``, ``Accept-Encoding``); either or both keep
    it from being caught by whatever load-shedding/bot heuristic was
    catching urllib. ``-f``/``--fail`` makes curl exit non-zero on a 4xx/5xx
    status instead of returning the error page as if it were a success, so
    that still surfaces as a retryable failure here, not a silent bad parse.
    """
    cmd = ["curl", "-sS", "-f", "--max-time", str(timeout_s), "-A", user_agent, url]
    result = subprocess.run(
        cmd, capture_output=True, timeout=timeout_s + 5, check=True
    )
    return result.stdout


def _fetch_page(
    limiter: RateLimiter,
    query: str,
    start: int,
    since_iso: str,
    page_size: int,
) -> ET.Element:
    q = f"{query} AND submittedDate:[{since_iso} TO 999912312359]"
    params = {
        "search_query": q,
        "start": start,
        "max_results": page_size,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"

    for attempt in range(1, FETCH_RETRIES + 1):
        limiter.wait()  # pace is enforced here, shared by every bucket thread
        try:
            return ET.fromstring(_curl_get(url, REQUEST_TIMEOUT_S))
        except TRANSIENT_ERRORS as exc:
            if attempt == FETCH_RETRIES:
                raise
            wait = RETRY_BACKOFF_S * attempt
            print(f"  (fetch failed: {exc!r}, retry {attempt}/{FETCH_RETRIES} in {wait:.0f}s)")
            time.sleep(wait)
    raise AssertionError("unreachable")  # loop always returns or raises


def scan_bucket(
    limiter: RateLimiter,
    name: str,
    query: str,
    since_iso: str,
    page_size: int,
    seen_ids: set[str],
) -> tuple[str, list[Paper], set[str]]:
    """Fetch one bucket's papers. Stops early once it hits an id already
    present in seen_ids (from a prior run's cache), since results are
    sorted newest-first — everything after that point was already scanned."""
    papers: list[Paper] = []
    new_ids: set[str] = set()
    start = 0
    total_results = None

    try:
        for page in range(MAX_PAGES_PER_BUCKET):
            root = _fetch_page(limiter, query, start, since_iso, page_size)
            if total_results is None:
                tr_el = root.find("os:totalResults", OS_NS)
                total_results = int(tr_el.text) if tr_el is not None and tr_el.text else -1
                print(f"[{name}] arXiv reports {total_results} total matches (date-filtered query)")

            entries = root.findall("a:entry", ATOM_NS)
            if not entries:
                break

            hit_cache = False
            for e in entries:
                p = _parse_entry(e)
                if p.arxiv_id in seen_ids:
                    hit_cache = True
                    break
                papers.append(p)
                new_ids.add(p.arxiv_id)

            start += page_size
            print(f"[{name}] fetched {len(papers)} new papers so far (page {page + 1})")

            if hit_cache:
                print(f"[{name}] hit cached id — rest of bucket already scanned, stopping early")
                break
            if len(entries) < page_size:
                break
        else:
            print(f"[{name}] WARNING: hit page cap ({MAX_PAGES_PER_BUCKET}), coverage incomplete")
    except TRANSIENT_ERRORS as exc:
        print(f"[{name}] FAILED: {exc}")

    return name, papers, new_ids


def run_scan(
    since_iso: str,
    page_size: int,
    min_interval_s: float,
    cache: dict[str, list[str]],
) -> dict[str, list[Paper]]:
    limiter = RateLimiter(min_interval_s)
    all_results: dict[str, list[Paper]] = {}

    # Sequential, not thread-pooled: the original (unrelated-project) version
    # of this script ran buckets concurrently behind the same limiter, safe
    # in principle since the limiter still serializes actual request
    # *dispatch* to 1/min_interval_s. In this container that still produced
    # near-simultaneous TCP connection setup from several threads (each
    # opening its own connection right as its first wait() cleared) and
    # arXiv (or the outbound proxy in front of it) returned 406 on every
    # request for the whole run, confirmed by testing the identical query
    # standalone (single thread) working fine. Buckets here are small enough
    # that the interleaving concurrency bought is not worth the risk of
    # reproducing that failure.
    for name, query in BUCKETS.items():
        _, papers, new_ids = scan_bucket(
            limiter, name, query, since_iso, page_size, set(cache.get(name, []))
        )
        all_results[name] = papers
        cache.setdefault(name, [])
        cache[name] = sorted(set(cache[name]) | new_ids)

    # Preserve the original BUCKETS ordering in the output regardless of
    # which thread finished first.
    return {name: all_results[name] for name in BUCKETS if name in all_results}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=730)
    ap.add_argument("--out-dir", default="scripts/research/out")
    ap.add_argument(
        "--page-size",
        type=int,
        default=DEFAULT_PAGE_SIZE,
        help="Results per API call. Higher = fewer requests = faster "
        "(arXiv tolerates up to ~2000).",
    )
    ap.add_argument(
        "--min-interval",
        type=float,
        default=DEFAULT_MIN_INTERVAL_S,
        help="Minimum seconds between requests, enforced globally across all buckets. "
        "Do not set below 3.0 — that's arXiv's own etiquette floor.",
    )
    ap.add_argument(
        "--cache-file",
        default=None,
        help="Path to a JSON file of previously-seen arxiv ids per bucket. "
        "Defaults to <out-dir>/seen_ids.json. Reruns stop each bucket's "
        "pagination as soon as they hit a cached id, instead of rescanning everything.",
    )
    ap.add_argument(
        "--no-cache",
        action="store_true",
        help="Ignore and don't update the cache file — always do a full rescan.",
    )
    args = ap.parse_args()

    if args.min_interval < DEFAULT_MIN_INTERVAL_S:
        print(
            f"WARNING: --min-interval {args.min_interval} is below arXiv's documented "
            f"etiquette of {DEFAULT_MIN_INTERVAL_S}s/request. Proceeding, but this risks "
            "a temporary block from arXiv."
        )

    since = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=args.days)
    since_iso = since.strftime("%Y%m%d%H%M")

    out_dir = pathlib.Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cache_path = pathlib.Path(args.cache_file) if args.cache_file else out_dir / "seen_ids.json"

    cache: dict[str, list[str]] = {}
    if not args.no_cache and cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
            n_known = sum(len(v) for v in cache.values())
            print(f"Loaded cache from {cache_path} ({n_known} known ids)")
        except json.JSONDecodeError:
            print(f"WARNING: could not parse cache file {cache_path}, starting fresh")

    t0 = time.monotonic()
    all_results = run_scan(since_iso, args.page_size, args.min_interval, cache)
    elapsed = time.monotonic() - t0

    if not args.no_cache:
        cache_path.write_text(json.dumps(cache, indent=2), encoding="utf-8")
        print(f"Updated cache at {cache_path}")

    json_path = out_dir / "arxiv_papers.json"
    json_path.write_text(
        json.dumps({k: [asdict(p) for p in v] for k, v in all_results.items()}, indent=2),
        encoding="utf-8",
    )

    md_lines = [f"# Paper scan: {', '.join(BUCKETS)} (last {args.days} days)", ""]
    generated_at = datetime.datetime.now(datetime.UTC).isoformat()
    md_lines.append(f"Generated {generated_at}Z via `scan_arxiv_papers.py` in {elapsed:.0f}s.")
    md_lines.append(
        "Code-link column is a regex match on the arXiv abstract+comment text only — "
        "**absence does not mean no code exists**, only that it wasn't self-reported in the "
        'abstract metadata. Verify manually before citing a paper as "has code".'
    )
    md_lines.append(
        "Papers already seen in a previous run (per the id cache) are **not** re-listed "
        "here — only new-since-last-run papers appear below."
    )
    md_lines.append("")

    for name, papers in all_results.items():
        with_code = [p for p in papers if p.has_code_signal]
        without_code = [p for p in papers if not p.has_code_signal]
        md_lines.append(f"## {name} — {len(papers)} papers ({len(with_code)} with a code link)")
        md_lines.append("")
        if with_code:
            md_lines.append("### Has code link in abstract")
            for p in with_code:
                links = ", ".join(p.code_links)
                abs_url = f"https://arxiv.org/abs/{p.arxiv_id}"
                cite = f"[{p.arxiv_id}]({abs_url})"
                md_lines.append(f"- **{p.title}** ({p.published}, {cite}) — {links}")
            md_lines.append("")
        md_lines.append(f"### No code link found in abstract ({len(without_code)})")
        for p in without_code:
            md_lines.append(
                f"- {p.title} ({p.published}, [{p.arxiv_id}](https://arxiv.org/abs/{p.arxiv_id}))"
            )
        md_lines.append("")

    md_path = out_dir / "arxiv_papers.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    print("\n=== SUMMARY ===")
    for name, papers in all_results.items():
        with_code_count = sum(p.has_code_signal for p in papers)
        print(f"{name}: {len(papers)} new papers, {with_code_count} with a code link in abstract")
    print(f"\nTotal wall time: {elapsed:.0f}s")
    print(f"Wrote {json_path} and {md_path}")


if __name__ == "__main__":
    main()
