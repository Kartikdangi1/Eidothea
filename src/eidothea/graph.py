"""One graph over everything a sweep knows: papers, topics, authors and citations.

Node ids are prefixed by kind so several landscapes can live in one graph::

    paper:2410.00122      attrs: title, created, categories, citations, salience
    topic:robotics/rl     attrs: taxonomy, group, label
    author:Jane Doe

Edges carry ``kind``: ``tagged`` (paper -> topic), ``cites`` (paper -> paper), ``wrote``
(author -> paper). A paper tagged by two taxonomies (say robotics and neuro) is what links
the two landscapes; a ``cites`` edge between papers of different topics is what links topics.

Inputs are the files the rest of the toolkit already writes:

* ``catalog.tsv[.gz]``   from ``eidothea analyze-sweep`` (id, created, categories, tags, ...)
* ``citations.tsv[.gz]`` from ``eidothea fetch-citations``       (id, citations, influential)
* ``references.tsv[.gz]`` from ``eidothea fetch-references``     (src, dst)
* ``abstracts.jsonl[.gz]`` from the harvesters                   (id, title, authors, abstract)
"""

from __future__ import annotations

import csv
import gzip
import json
from collections import Counter
from collections.abc import Iterable, Iterator
from itertools import combinations
from pathlib import Path

import networkx as nx

from eidothea import taxonomy as _taxonomy

PAPER, TOPIC, AUTHOR = "paper:", "topic:", "author:"


def _open(path: str | Path):
    path = Path(path)
    return gzip.open(path, "rt", encoding="utf-8") if path.suffix == ".gz" else open(path, encoding="utf-8")


def _tsv(path: str | Path) -> Iterator[dict[str, str]]:
    with _open(path) as f:
        yield from csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)


def _jsonl(path: str | Path) -> Iterator[dict]:
    with _open(path) as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def _topic_meta(name: str) -> dict[str, tuple[str, str]]:
    return {sid: (group, label) for sid, group, label, _rx in _taxonomy.load(name).SUBFIELDS}


# ----------------------------------------------------------------------------- build


def build(
    catalog: str | Path,
    *,
    taxonomy: str = "robotics",
    citations: str | Path | None = None,
    references: str | Path | None = None,
    abstracts: str | Path | None = None,
    since: str = "",
    authors: bool = False,
) -> nx.DiGraph:
    """Build the graph from one sweep. ``since`` is an ISO date prefix filter on ``created``."""
    g = nx.DiGraph(taxonomies=[taxonomy])
    meta = _topic_meta(taxonomy)
    short = taxonomy.removesuffix("_taxonomy")
    for row in _tsv(catalog):
        if since and row.get("created", "") < since:
            continue
        pid = PAPER + row["id"]
        g.add_node(pid, kind="paper", title=row.get("title", ""), created=row.get("created", ""),
                   categories=row.get("categories", ""), salience=float(row.get("salience") or 0),
                   citations=0)
        for tag in filter(None, row.get("tags", "").split(",")):
            _link_topic(g, pid, short, tag, meta)
    if citations:
        for row in _tsv(citations):
            pid = PAPER + row["id"]
            if pid in g:
                g.nodes[pid]["citations"] = int(row.get("citations") or 0)
    if references:
        add_references(g, references)
    if abstracts and authors:
        for rec in _jsonl(abstracts):
            pid = PAPER + rec["id"]
            if pid in g:
                for name in rec.get("authors") or []:
                    g.add_node(AUTHOR + name, kind="author")
                    g.add_edge(AUTHOR + name, pid, kind="wrote")
    return g


def _link_topic(g: nx.DiGraph, pid: str, taxonomy: str, tag: str, meta: dict) -> None:
    tid = f"{TOPIC}{taxonomy}/{tag}"
    if tid not in g:
        group, label = meta.get(tag, ("", tag))
        g.add_node(tid, kind="topic", taxonomy=taxonomy, group=group, label=label)
    g.add_edge(pid, tid, kind="tagged")


def add_references(g: nx.DiGraph, references: str | Path, *, external: bool = False) -> int:
    """Add ``cites`` edges from a ``src<TAB>dst`` file. Cited papers outside the sweep are
    skipped unless ``external`` (then they become bare paper nodes). Returns edges added."""
    n = 0
    for row in _tsv(references):
        src, dst = PAPER + row["src"], PAPER + row["dst"]
        if src not in g or src == dst:
            continue
        if dst not in g:
            if not external:
                continue
            g.add_node(dst, kind="paper", title="", created="", categories="", salience=0.0,
                       citations=0, external=True)
        g.add_edge(src, dst, kind="cites")
        n += 1
    return n


def add_taxonomy(g: nx.DiGraph, name: str, abstracts: str | Path) -> int:
    """Tag the graph's papers with a second taxonomy (title + abstract), linking landscapes."""
    mod = _taxonomy.load(name)
    meta = _topic_meta(name)
    short = name.removesuffix("_taxonomy")
    n = 0
    for rec in _jsonl(abstracts):
        pid = PAPER + rec["id"]
        if pid in g:
            for tag in mod.tag(rec.get("title", ""), rec.get("abstract", "")):
                _link_topic(g, pid, short, tag, meta)
                n += 1
    if short not in g.graph["taxonomies"]:
        g.graph["taxonomies"].append(short)
    return n


# ----------------------------------------------------------------------------- views


def nodes_of(g: nx.DiGraph, kind: str) -> list[str]:
    return [n for n, d in g.nodes(data=True) if d.get("kind") == kind]


def edges_of(g: nx.DiGraph, kind: str) -> Iterable[tuple[str, str]]:
    return ((u, v) for u, v, d in g.edges(data=True) if d.get("kind") == kind)


def citation_graph(g: nx.DiGraph) -> nx.DiGraph:
    """Paper -> paper subgraph with node attributes kept."""
    c = nx.DiGraph()
    c.add_nodes_from((n, d) for n, d in g.nodes(data=True) if d.get("kind") == "paper")
    c.add_edges_from(edges_of(g, "cites"))
    return c


def topics_of(g: nx.DiGraph, paper: str) -> list[str]:
    return [v for v in g.successors(paper) if g.nodes[v].get("kind") == "topic"]


def topic_graph(g: nx.DiGraph) -> nx.Graph:
    """Topic-topic graph. Edge ``papers`` = papers carrying both topics; ``cites`` = citations
    running between papers of the two topics (either direction); ``weight`` = Jaccard of the
    two topics' paper sets, so big topics do not dominate."""
    t = nx.Graph()
    size: Counter[str] = Counter()
    shared: Counter[tuple[str, str]] = Counter()
    for p in nodes_of(g, "paper"):
        ts = sorted(topics_of(g, p))
        size.update(ts)
        shared.update(combinations(ts, 2))
    for tid, n in size.items():
        t.add_node(tid, papers=n, **{k: v for k, v in g.nodes[tid].items() if k != "kind"})
    for (a, b), n in shared.items():
        t.add_edge(a, b, papers=n, cites=0, weight=n / (size[a] + size[b] - n))
    for u, v in edges_of(g, "cites"):
        for a in topics_of(g, u):
            for b in topics_of(g, v):
                if a != b:
                    if not t.has_edge(a, b):
                        t.add_edge(a, b, papers=0, cites=0, weight=0.0)
                    t[a][b]["cites"] += 1
    return t


def coupling_graph(g: nx.DiGraph, *, min_shared: int = 2) -> nx.Graph:
    """Bibliographic coupling: two papers are linked by the number of references they share."""
    cited_by: dict[str, list[str]] = {}
    for u, v in edges_of(g, "cites"):
        cited_by.setdefault(v, []).append(u)
    shared: Counter[tuple[str, str]] = Counter()
    for citers in cited_by.values():
        if len(citers) <= 200:  # a survey cited by thousands would add millions of weak pairs
            shared.update(combinations(sorted(citers), 2))
    c = nx.Graph()
    c.add_weighted_edges_from((a, b, n) for (a, b), n in shared.items() if n >= min_shared)
    return c


# ----------------------------------------------------------------------------- analysis


def rank_papers(g: nx.DiGraph, top: int = 20) -> list[tuple[str, float]]:
    """PageRank on the citation graph; falls back to citation counts when there are no edges."""
    c = citation_graph(g)
    if c.number_of_edges():
        score = nx.pagerank(c)
    else:
        score = {n: float(d.get("citations", 0)) for n, d in c.nodes(data=True)}
    return sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))[:top]


def communities(t: nx.Graph, *, seed: int = 0) -> list[list[str]]:
    """Louvain communities of a topic (or coupling) graph, largest first."""
    if not t.number_of_edges():
        return [[n] for n in sorted(t)]
    parts = nx.community.louvain_communities(t, weight="weight", seed=seed)
    return sorted((sorted(p) for p in parts), key=lambda p: (-len(p), p))


def bridges(g: nx.DiGraph, top: int = 20) -> list[tuple[str, int, list[str]]]:
    """Papers that connect topic communities: ``(paper, n_communities, topics)``, widest first.
    Ties are broken by citation count."""
    comm = {tid: i for i, part in enumerate(communities(topic_graph(g))) for tid in part}
    out = []
    for p in nodes_of(g, "paper"):
        ts = topics_of(g, p)
        span = len({comm[t] for t in ts if t in comm})
        if span >= 2:
            out.append((p, span, sorted(ts)))
    out.sort(key=lambda r: (-r[1], -g.nodes[r[0]].get("citations", 0), r[0]))
    return out[:top]


def group_bridges(g: nx.DiGraph, group_a: str, group_b: str, top: int = 0) -> list[tuple[str, list[str], list[str]]]:
    """Papers tagged with a topic from taxonomy group ``group_a`` *and* one from ``group_b``:
    ``(paper, topics in a, topics in b)``. Unlike ``bridges`` (which depends on Louvain clusters) this
    asks a fixed question, e.g. which papers combine uncertainty (group "A uncertainty") with
    white-box or verified methods (group "B white box"). Sorted by citations, then by
    number of topics spanned, then id. ``top`` = 0 returns all."""
    out = []
    for p in nodes_of(g, "paper"):
        ts = topics_of(g, p)
        a = sorted(t for t in ts if g.nodes[t].get("group") == group_a)
        b = sorted(t for t in ts if g.nodes[t].get("group") == group_b)
        if a and b:
            out.append((p, a, b))
    out.sort(key=lambda r: (-g.nodes[r[0]].get("citations", 0), -(len(r[1]) + len(r[2])), r[0]))
    return out[:top] if top else out


def topic_flow(g: nx.DiGraph) -> Counter[tuple[str, str]]:
    """Directed citation counts ``(citing topic, cited topic)``: which fields build on which."""
    flow: Counter[tuple[str, str]] = Counter()
    for u, v in edges_of(g, "cites"):
        for a in topics_of(g, u):
            for b in topics_of(g, v):
                flow[(a, b)] += 1
    return flow


# ----------------------------------------------------------------------------- io


def save(g: nx.Graph, path: str | Path) -> None:
    """``.json[.gz]`` (node-link, lossless) or ``.graphml`` (for Gephi / Cytoscape)."""
    path = Path(path)
    if path.name.endswith(".graphml"):
        h = g.copy()
        h.graph = {k: ",".join(v) if isinstance(v, list) else v for k, v in g.graph.items()}
        nx.write_graphml(h, path)
        return
    data = json.dumps(nx.node_link_data(g, edges="edges"), separators=(",", ":"))
    if path.suffix == ".gz":
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(data)
    else:
        path.write_text(data, encoding="utf-8")


def load(path: str | Path) -> nx.DiGraph:
    with _open(path) as f:
        return nx.node_link_graph(json.load(f), edges="edges")


def report(g: nx.DiGraph, top: int = 15) -> str:
    """Markdown summary of the linked landscape."""
    papers, topics = nodes_of(g, "paper"), nodes_of(g, "topic")
    n_cites = sum(1 for _ in edges_of(g, "cites"))
    t = topic_graph(g)

    def title(p: str) -> str:
        return (g.nodes[p].get("title") or "(outside the sweep)").replace("|", "/")

    def label(tid: str) -> str:
        return g.nodes[tid].get("label") or tid

    md = [
        "# Literature graph",
        "",
        f"{len(papers)} papers, {len(topics)} topics "
        f"({', '.join(g.graph.get('taxonomies', []))}), {n_cites} citation links.",
        "",
        "## Most central papers",
        "",
        "PageRank over citation links." if n_cites else "No citation links loaded: ranked by citation count.",
        "",
        "| Paper | Score | Title |",
        "|---|---|---|",
    ]
    md += [f"| {p.removeprefix(PAPER)} | {s:.4g} | {title(p)} |" for p, s in rank_papers(g, top)]
    md += ["", "## Topic communities", ""]
    for i, part in enumerate(communities(t), 1):
        md.append(f"{i}. " + ", ".join(label(x) for x in part))
    md += ["", "## Strongest topic links", "", "| Topic A | Topic B | Shared papers | Citations between | Overlap |",
           "|---|---|---|---|---|"]
    strongest = sorted(t.edges(data=True), key=lambda e: (-e[2]["weight"], e[0], e[1]))[:top]
    md += [f"| {label(a)} | {label(b)} | {d['papers']} | {d['cites']} | {d['weight']:.3f} |" for a, b, d in strongest]
    md += ["", "## Bridge papers", "", "Papers whose topics sit in different communities.", "",
           "| Paper | Communities | Title |", "|---|---|---|"]
    md += [f"| {p.removeprefix(PAPER)} | {n} | {title(p)} |" for p, n, _ in bridges(g, top)]
    return "\n".join(md) + "\n"


# ----------------------------------------------------------------------------- cli


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="eidothea graph", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="build a graph from a sweep's files")
    b.add_argument("catalog")
    b.add_argument("--out", required=True, help=".json, .json.gz or .graphml")
    b.add_argument("--taxonomy", default="robotics", help="taxonomy the catalog's tags come from")
    b.add_argument("--citations")
    b.add_argument("--references")
    b.add_argument("--abstracts")
    b.add_argument("--also-tag", action="append", default=[], metavar="TAXONOMY",
                   help="tag papers with another taxonomy too (needs --abstracts); repeatable")
    b.add_argument("--authors", action="store_true", help="add author nodes (needs --abstracts)")
    b.add_argument("--since", default="", help="keep papers created on or after this date")
    r = sub.add_parser("report", help="write the Markdown summary of a saved graph")
    r.add_argument("graph")
    r.add_argument("--out")
    r.add_argument("--top", type=int, default=15)
    e = sub.add_parser("export", help="convert a saved graph (e.g. to .graphml)")
    e.add_argument("graph")
    e.add_argument("--out", required=True)
    e.add_argument("--view", choices=["full", "citations", "topics", "coupling"], default="full")
    args = ap.parse_args(argv)

    if args.cmd == "build":
        if (args.also_tag or args.authors) and not args.abstracts:
            ap.error("--also-tag and --authors need --abstracts")
        g = build(args.catalog, taxonomy=args.taxonomy, citations=args.citations,
                  references=args.references, abstracts=args.abstracts, since=args.since,
                  authors=args.authors)
        for name in args.also_tag:
            add_taxonomy(g, name, args.abstracts)
        save(g, args.out)
        print(f"{g.number_of_nodes()} nodes, {g.number_of_edges()} edges -> {args.out}")
    elif args.cmd == "report":
        text = report(load(args.graph), args.top)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
        else:
            print(text, end="")
    else:
        g = load(args.graph)
        view = {"full": lambda: g, "citations": lambda: citation_graph(g),
                "topics": lambda: topic_graph(g), "coupling": lambda: coupling_graph(g)}[args.view]()
        save(view, args.out)
        print(f"{view.number_of_nodes()} nodes, {view.number_of_edges()} edges -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
