"""``eidothea <command> [args]``: one entry point for every tool in the package."""

from __future__ import annotations

import importlib
import sys

from eidothea import __version__

# command -> (module, one-line help). Order is the order of a normal run.
COMMANDS: dict[str, tuple[str, str]] = {
    # harvest
    "harvest-arxiv-oai": ("sources.harvest_arxiv_oai", "bulk arXiv metadata for a category set (OAI-PMH)"),
    "harvest-biorxiv": ("sources.harvest_biorxiv", "bioRxiv metadata for a date range"),
    "fetch-openreview": ("sources.fetch_openreview", "OpenReview venue submissions"),
    "crossref-scan": ("sources.crossref_scan", "journal articles from Crossref"),
    "fetch-citations": ("sources.fetch_citations", "citation counts (Semantic Scholar)"),
    "fetch-references": ("sources.fetch_references", "citation edges: who cites whom (Semantic Scholar)"),
    # probe
    "scan-arxiv-topics": ("probes.scan_arxiv_topics", "topic probes: counts per half-year + top papers"),
    "scan-arxiv-neuro": ("probes.scan_arxiv_neuro", "neuroscience / cognition probes"),
    "scan-arxiv-monthly": ("probes.scan_arxiv_monthly", "per-month counts for a query"),
    "scan-arxiv-papers": ("probes.scan_arxiv_papers", "theme-bucket scan of recent papers"),
    # analyse
    "analyze-robotics-sweep": ("analysis.analyze_robotics_sweep", "tag, count and rank a full harvest (--taxonomy)"),
    "trend-counts": ("analysis.trend_counts", "share of papers per trend, first vs last six months"),
    "body-map": ("analysis.body_map", "papers by body system"),
    "robot-map": ("analysis.robot_map", "papers by robot subsystem"),
    "actuator-map": ("analysis.actuator_map", "papers by actuator technology"),
    # link
    "graph": ("graph", "build / report / export the linked literature graph (NetworkX)"),
    # publish
    "build-landscape-tables": ("report.build_landscape_tables", "Markdown tables for a landscape document"),
    "build-literature-catalog": ("report.build_literature_catalog", "ranked catalog from a theme scan"),
    "build-neuro-catalog": ("report.build_neuro_catalog", "ranked catalog from the neuro probes"),
    "build-papers-bibliography": ("report.build_papers_bibliography", "BibTeX + manifest for cited papers"),
    "download-arxiv-pdfs": ("sources.download_arxiv_pdfs", "PDFs for your own reading (never redistributed)"),
    "download-cited-papers": ("sources.download_cited_papers", "PDFs for every paper in a manifest"),
}


def usage() -> str:
    width = max(map(len, COMMANDS))
    lines = [f"eidothea {__version__}", "", "usage: eidothea <command> [args]   (each command has --help)", ""]
    lines += [f"  {name:<{width}}  {text}" for name, (_, text) in COMMANDS.items()]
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
    module = importlib.import_module(f"eidothea.{COMMANDS[name][0]}")
    sys.argv = [f"eidothea {name}", *argv[1:]]
    return int(module.main() or 0)


if __name__ == "__main__":
    raise SystemExit(main())
