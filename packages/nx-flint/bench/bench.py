"""nx-flint vs NetworkX on real graphs from SNAP. Results must be identical; times include graph conversion.

  python bench/bench.py [facebook|astro|all]     graphs are downloaded once into bench/data/ (not committed)
"""
import gzip
import os
import sys
import time
import urllib.request

import networkx as nx

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
GRAPHS = {
    "facebook": "https://snap.stanford.edu/data/facebook_combined.txt.gz",
    "astro": "https://snap.stanford.edu/data/ca-AstroPh.txt.gz",
}
CASES = [
    ("betweenness_centrality (k=300)", lambda G, **b: nx.betweenness_centrality(G, k=300, seed=42, **b)),
    ("closeness_centrality", lambda G, **b: nx.closeness_centrality(G, **b)),
    ("triangles", lambda G, **b: nx.triangles(G, **b)),
    ("clustering", lambda G, **b: nx.clustering(G, **b)),
    ("transitivity", lambda G, **b: nx.transitivity(G, **b)),
    ("core_number", lambda G, **b: nx.core_number(G, **b)),
]


def load(name):
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, os.path.basename(GRAPHS[name]))
    if not os.path.exists(path):
        urllib.request.urlretrieve(GRAPHS[name], path)
    with gzip.open(path, "rt") as f:
        G = nx.parse_edgelist((ln for ln in f if not ln.startswith("#")), nodetype=int)
    G.remove_edges_from(nx.selfloop_edges(G))
    return G


def timed(fn):
    t = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - t


def main():
    nx.config.cache_converted_graphs = False  # every call pays for its conversion
    which = sys.argv[1] if len(sys.argv) > 1 else "facebook"
    for name in GRAPHS if which == "all" else [which]:
        G = load(name)
        sys.stdout.write(f"\n{name}: {G.number_of_nodes():,} nodes, {G.number_of_edges():,} edges\n")
        sys.stdout.write(f"{'algorithm':32} {'networkx':>10} {'nx-flint':>10} {'speedup':>8}  identical\n")
        for label, run in CASES:
            run(nx.barabasi_albert_graph(400, 3, seed=1), backend="flint")  # compile once (cached on disk afterwards)
            ref, t_nx = timed(lambda: run(G))
            got, t_fl = timed(lambda: run(G, backend="flint"))
            sys.stdout.write(f"{label:32} {t_nx:9.2f}s {t_fl:9.3f}s {t_nx / t_fl:7.1f}x  {got == ref}\n")


if __name__ == "__main__":
    main()
