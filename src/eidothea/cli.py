"""``eidothea <command> [args]``: one entry point for every tool in the package."""

from __future__ import annotations

import importlib
import sys

from eidothea import __version__

# Sections of `eidothea --help`, in the order of a normal run: command -> (module[:function], one-line help).
GROUPS: dict[str, dict[str, tuple[str, str]]] = {
    "start here": {
        "build": ("pipeline:main_build", "a whole field in one go: discover, snowball, venues, feeds, catalog"),
        "doctor": ("pipeline:main_doctor", "what is configured: settings, sources, model tier, store"),
    },
    "find papers (into the paper store)": {
        "discover": ("discover.run", "a probe set across arXiv, OpenAlex, Semantic Scholar, Europe PMC, ... at once"),
        "recommend": ("discover.citations", "papers like the set's best ones (Semantic Scholar recommendations)"),
        "snowball": ("discover.snowball", "papers the field's top papers cite, and papers citing them (OpenAlex)"),
        "venues": ("discover.venues", "scan proceedings sites completely; sniff, add and suggest venues"),
        "feeds": ("discover.feeds", "early discovery: arXiv daily, HF papers, bio/medRxiv, journal early access; watch, lead"),
        "ingest": ("discover.ingest:main_ingest", "add papers by arXiv id, DOI or URL"),
        "import-refs": ("discover.ingest:main_import", "import BibTeX/RIS/CSV (Google Scholar, Zotero, Publish or Perish)"),
        "enrich": ("discover.enrich:main_enrich", "fill missing abstracts; Hugging Face models/datasets; GitHub stars"),
        "trending": ("discover.enrich:main_trending", "recent papers by attention: HN points, HF upvotes, likes, stars"),
        "semantic": ("semantic", "rank by meaning; find papers the probes missed; similar papers; duplicates"),
        "store": ("store_cli", "the paper store: stats, search, show, export to the scan layout"),
        "recall": ("recall", "coverage: share of a reference set (survey reference lists) the store holds"),
    },
    "read papers": {
        "fetch-fulltext": ("fulltext.fetch", "full text of each paper: local files, S2ORC, arXiv, PMC, open-access PDFs"),
        "find-free": ("fulltext.free_versions", "legal free versions of paywalled papers (OA copies, preprints, author pages)"),
        "fetch-s2orc": ("fulltext.s2orc_download", "download the S2ORC full-text dataset (needs S2_API_KEY)"),
        "ask": ("ask", "ask the papers a question: best passages, and a quote-checked answer with a model"),
        "cite": ("bib", "BibTeX, RIS or CSL-JSON of a set's papers, or straight into Zotero"),
        "summarize": ("summarize.cli", "evidence card + verified model summary of each full text"),
    },
    "harvest whole fields": {
        "harvest-arxiv-oai": ("sources.harvest_arxiv_oai", "bulk arXiv metadata for a category set (OAI-PMH)"),
        "harvest-biorxiv": ("sources.harvest_biorxiv", "bioRxiv metadata for a subject and date range"),
        "fetch-openreview": ("sources.fetch_openreview", "public OpenReview submissions of a venue"),
        "crossref-scan": ("sources.crossref_scan", "journal articles from Crossref"),
        "fetch-citations": ("sources.fetch_citations", "citation counts (Semantic Scholar)"),
        "fetch-references": ("sources.fetch_references", "citation edges: who cites whom (Semantic Scholar)"),
    },
    "probe questions (probe sets: eidothea.probes.sets.BUILTIN)": {
        "scan-arxiv-topics": ("probes.topics", "a probe set: counts per window + most relevant papers"),
        "scan-arxiv-recent": ("probes.recent", "a probe set: every new paper, updated incrementally"),
        "scan-arxiv-monthly": ("probes.monthly", "one query, month by month, full records"),
        "harvest-arxiv-queries": ("probes.harvest_queries", "a corpus from a probe set's queries (relevance-capped)"),
    },
    "analyse": {
        "analyze-sweep": ("analysis.analyze_sweep", "tag, count and rank a harvest with a taxonomy"),
        "scan-to-sweep": ("analysis.scan_to_sweep", "a probe scan as a tagged sweep, ready for the graph"),
        "trend-counts": ("analysis.trend_counts", "share of a scan's papers per trend, first vs last months"),
        "body-map": ("analysis.body_map", "papers by body system, beside their robot counterpart"),
        "robot-map": ("analysis.robot_map", "papers by robot subsystem"),
        "actuator-map": ("analysis.actuator_map", "papers by actuator technology"),
    },
    "link and publish": {
        "graph": ("graph", "build / report / export the linked literature graph (NetworkX)"),
        "build-catalog": ("report.build_catalog", "ranked catalog and growth tables from a scan"),
        "build-landscape-tables": ("report.build_landscape_tables", "Markdown tables for a landscape document"),
        "build-bibliography": ("report.build_bibliography", "BibTeX + manifest for a list of arXiv ids"),
        "tex-to-unicode": ("report.tex_to_unicode_md", "TeX in Markdown to plain Unicode, for viewers without math"),
        "download-pdfs": ("sources.download_pdfs", "PDFs for your own reading (never redistributed)"),
    },
    "serve": {
        "mcp": ("mcp_server", "MCP server: any MCP-capable model drives the pipeline (needs eidothea[mcp])"),
    },
}
COMMANDS: dict[str, tuple[str, str]] = {name: entry for cmds in GROUPS.values() for name, entry in cmds.items()}


def usage() -> str:
    width = max(map(len, COMMANDS))
    lines = [f"eidothea {__version__}", "", "usage: eidothea <command> [args]   (each command has --help)", ""]
    for group, cmds in GROUPS.items():
        lines += [f"{group}:"] + [f"  {name:<{width}}  {text}" for name, (_, text) in cmds.items()] + [""]
    lines.append("Python: from eidothea import api as eid; eid.build(eid.open_store(), 'robot_learning')")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("-h", "--help"):
        print(usage())
        return 0
    if argv[0] == "--version":
        print(__version__)
        return 0
    name = argv[0]
    if name not in COMMANDS:
        print(f"eidothea: unknown command '{name}'\n\n{usage()}", file=sys.stderr)
        return 2
    target, _, func = COMMANDS[name][0].partition(":")
    module = importlib.import_module(f"eidothea.{target}")
    sys.argv = [f"eidothea {name}", *argv[1:]]
    return int(getattr(module, func or "main")() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
