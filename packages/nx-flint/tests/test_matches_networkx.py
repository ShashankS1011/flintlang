"""Every nx-flint function returns exactly what NetworkX returns, and runs natively."""
import networkx as nx
import pytest

import flintlang
import nx_flint.interface

nx.config.warnings_to_ignore.add("cache")

UNDIRECTED = {
    "karate": nx.karate_club_graph(),
    "scale-free": nx.barabasi_albert_graph(600, 4, seed=1),
    "sparse": nx.gnp_random_graph(400, 0.01, seed=3),          # several components, isolated nodes
    "self-loops": nx.Graph([(0, 0), (0, 1), (1, 2), (2, 0), (2, 3)]),
    "string labels": nx.relabel_nodes(nx.cycle_graph(30), str),
}
DIRECTED = {
    "random digraph": nx.gnp_random_graph(300, 0.03, seed=2, directed=True),
    "directed cycle": nx.cycle_graph(40, create_using=nx.DiGraph),
}
def weighted(G, seed, choices):
    import random
    rnd = random.Random(seed)
    G = G.copy()
    for u, v in G.edges:
        G[u][v]["w"] = rnd.choice(choices)
    return G


WEIGHTED = {
    "int weights": weighted(nx.barabasi_albert_graph(300, 3, seed=5), 1, [1, 2, 3, 5]),
    "float weights": weighted(nx.gnp_random_graph(250, 0.03, seed=6), 2, [0.1, 0.2, 0.3, 0.7, 1.5]),
    "mixed, zero and missing": weighted(nx.karate_club_graph(), 3, [0, 1, 2.5, 0.5, True]),
    "weighted digraph": weighted(nx.gnp_random_graph(200, 0.04, seed=7, directed=True), 4, [1.0, 0.25, 3.0]),
    "mixed digraph": weighted(nx.gnp_random_graph(200, 0.04, seed=8, directed=True), 4, [1, 0.25, 3]),
    "ties everywhere": weighted(nx.grid_2d_graph(12, 12), 5, [1.0]),
}
for u, v in list(WEIGHTED["mixed, zero and missing"].edges)[::7]:
    del WEIGHTED["mixed, zero and missing"][u][v]["w"]  # networkx's default weight, 1

TINY = {
    "empty": nx.Graph(),
    "empty digraph": nx.DiGraph(),
    "one node": nx.path_graph(1),
    "one node digraph": nx.path_graph(1, create_using=nx.DiGraph),
}


def outcome(fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - the same error is the same outcome
        return type(e)


def ordered(x):
    """A result with every dict, set and generator turned into a list, so iteration order counts too."""
    if isinstance(x, dict):
        return [(k, ordered(v)) for k, v in x.items()]
    if isinstance(x, (set, list, tuple)) or hasattr(x, "__next__"):
        return [ordered(v) for v in x]
    return (type(x), x)


def same(name, G, *args, **kw):
    fn = getattr(nx, name)
    got = outcome(lambda: ordered(fn(G, *args, backend="flint", **kw)))
    assert got == outcome(lambda: ordered(fn(G, *args, **kw)))


@pytest.mark.parametrize("G", [*UNDIRECTED.values(), *DIRECTED.values()], ids=[*UNDIRECTED, *DIRECTED])
def test_centrality_and_cores(G):
    same("betweenness_centrality", G)
    same("betweenness_centrality", G, normalized=False, endpoints=True)
    same("betweenness_centrality", G, k=min(10, len(G)), seed=7)
    same("closeness_centrality", G)
    same("closeness_centrality", G, wf_improved=False)
    same("closeness_centrality", G, u=next(iter(G)))
    if nx.number_of_selfloops(G) == 0:
        same("core_number", G)


@pytest.mark.parametrize("G", UNDIRECTED.values(), ids=UNDIRECTED)
def test_clustering(G):
    first = next(iter(G))
    for name in ("triangles", "clustering", "transitivity", "average_clustering"):
        same(name, G)
    same("triangles", G, nodes=first)
    same("clustering", G, nodes=list(G)[:5])
    same("average_clustering", G, count_zeros=False)


@pytest.mark.parametrize("G", [*UNDIRECTED.values(), *DIRECTED.values(), *TINY.values()],
                         ids=[*UNDIRECTED, *DIRECTED, *TINY])
def test_components_and_bfs(G):
    same("connected_components", G)
    same("number_connected_components", G)
    same("all_pairs_shortest_path_length", G)
    same("all_pairs_shortest_path_length", G, cutoff=2)
    same("square_clustering", G)
    if len(G):
        first = next(iter(G))
        for cutoff in (None, 0, 1, 2.5, -1):
            same("single_source_shortest_path_length", G, first, cutoff=cutoff)
        same("square_clustering", G, nodes=first)
        same("square_clustering", G, nodes=list(G)[:5])
    same("single_source_shortest_path_length", G, "not a node")


@pytest.mark.parametrize("G", TINY.values(), ids=TINY)
def test_tiny_graphs(G):
    same("betweenness_centrality", G)
    same("betweenness_centrality", G, k=len(G), seed=7)
    same("closeness_centrality", G)
    same("core_number", G)
    if not G.is_directed():
        for name in ("triangles", "clustering", "transitivity", "average_clustering"):
            same(name, G)


def test_arguments_outside_the_graph():
    # Nodes and sample sizes the graph doesn't have raise the same error as networkx, not a KeyError.
    G = nx.karate_club_graph()
    same("closeness_centrality", G, u=999)
    same("closeness_centrality", G, u=[999])     # unhashable: networkx reports it as a missing node too
    same("closeness_centrality", DIRECTED["directed cycle"], u=999)
    with pytest.raises(nx.NodeNotFound, match="Source 999 is not in G"):
        nx.closeness_centrality(G, u=999, backend="flint")
    same("betweenness_centrality", G, k=0, seed=7)
    same("betweenness_centrality", G, k=len(G) + 1, seed=7)
    same("triangles", G, nodes=999)
    same("triangles", G, nodes=[0, 999])
    same("clustering", G, nodes=999)
    same("clustering", G, nodes=[0, 999])
    same("average_clustering", G, nodes=[])


@pytest.mark.parametrize("G", WEIGHTED.values(), ids=WEIGHTED)
def test_weighted_shortest_paths(G):
    same("betweenness_centrality", G, weight="w")
    same("betweenness_centrality", G, weight="w", normalized=False, endpoints=True)
    same("betweenness_centrality", G, k=min(20, len(G)), seed=3, weight="w")
    assert nx_flint.interface.BackendInterface.can_run("betweenness_centrality", (G,), {"weight": "w"}) is True
    # closeness with a mix of int and float distances is declined: networkx's sum() switches from int to
    # float arithmetic partway through the dict, which the kernel's float sum would not reproduce.
    mixed = {type(d.get("w", 1)) is float for _, _, d in G.edges(data=True)} == {True, False}
    if mixed:
        assert isinstance(nx_flint.interface.BackendInterface.can_run("closeness_centrality", (G,), {"distance": "w"}), str)
        return
    same("closeness_centrality", G, distance="w")
    same("closeness_centrality", G, distance="w", wf_improved=False)
    same("closeness_centrality", G, u=next(iter(G)), distance="w")


def test_weights_networkx_rejects_or_we_decline():
    G = nx.path_graph(5)
    G[1][2]["w"] = -1
    same("closeness_centrality", G, distance="w")           # ValueError: Contradictory paths found
    same("betweenness_centrality", G, weight="w")
    G[1][2]["w"] = None                                      # closeness skips the edge; betweenness can't add None
    same("closeness_centrality", G, distance="w")
    assert isinstance(nx_flint.interface.BackendInterface.can_run("betweenness_centrality", (G,), {"weight": "w"}), str)
    G[1][2]["w"] = float("nan")
    assert isinstance(nx_flint.interface.BackendInterface.can_run("closeness_centrality", (G,), {"distance": "w"}), str)
    G[1][2]["w"] = 2 ** 60
    assert isinstance(nx_flint.interface.BackendInterface.can_run("closeness_centrality", (G,), {"distance": "w"}), str)


def test_kernels_ran_natively():
    native = {name for (mod, name, sig), how in flintlang.jit_report().items() if how == "native"}
    assert native >= {"betweenness", "closeness", "triangles", "core_number", "betweenness_weighted",
                      "closeness_weighted", "components", "bfs_lengths", "squares"}


def test_declines_what_it_cannot_do():
    G = nx.karate_club_graph()
    assert isinstance(nx_flint.interface.BackendInterface.can_run("clustering", (G,), {"weight": "weight"}), str)
    assert isinstance(nx_flint.interface.BackendInterface.can_run("betweenness_centrality", (G,), {"weight": len}), str)
