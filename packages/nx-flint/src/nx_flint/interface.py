"""The NetworkX backend interface: algorithms Flint runs natively, with NetworkX's exact results.

Anything unsupported (weights, multigraphs, directed clustering) is declined in `can_run`, and
NetworkX runs its own implementation instead.
"""
import networkx as nx
from networkx.algorithms.centrality.betweenness import _rescale

from nx_flint import kernels
from nx_flint.graph import FlintGraph, edge_weights


def _arg(args, kwargs, i, name):
    return args[i] if len(args) > i else kwargs.get(name)


def _unsupported(name, args, kwargs):
    """Why this call can't run here, or None."""
    G = args[0] if args else kwargs.get("G")
    if getattr(G, "is_multigraph", lambda: False)():
        return "multigraphs are not supported"
    if isinstance(G, FlintGraph):
        G = G.graph
    if name == "betweenness_centrality" and _arg(args, kwargs, 3, "weight") is not None:
        w = _arg(args, kwargs, 3, "weight")
        if not isinstance(w, str):
            return "a weight function is not supported"
        _, skip, why = edge_weights(G._adj, list(G), w)
        return why or ("a weight of None is not supported" if any(skip) else None)
    if name in ("clustering", "average_clustering") and _arg(args, kwargs, 2, "weight") is not None:
        return "weight= is not supported"
    if name == "closeness_centrality":
        if kwargs.get("sp") is not None:
            return "sp= is not supported"
        d = _arg(args, kwargs, 2, "distance")
        if d is not None:
            if not isinstance(d, str):
                return "a distance function is not supported"
            return edge_weights(G._pred if G.is_directed() else G._adj, list(G), d, same_type=True)[2]
    if name in ("clustering", "average_clustering", "transitivity") and G.is_directed():
        return "directed graphs are not supported"
    if name in ("single_source_shortest_path_length", "all_pairs_shortest_path_length"):
        cutoff = _arg(args, kwargs, 2 if name.startswith("single") else 1, "cutoff")
        if cutoff is not None and type(cutoff) not in (int, float):
            return "cutoff must be an int or a float"
    return None


def _clustering(G):
    tri = kernels.triangles(G.offs, G.tgts)
    deg = G.degrees_without_selfloops()
    return tri, deg


class BackendInterface:
    @staticmethod
    def convert_from_nx(G, *args, **kwargs):
        return FlintGraph(G)

    @staticmethod
    def convert_to_nx(obj, *, name=None):
        return obj.graph if isinstance(obj, FlintGraph) else obj

    @staticmethod
    def can_run(name, args, kwargs):
        why = _unsupported(name, args, kwargs)
        return True if why is None else why

    @staticmethod
    def betweenness_centrality(G, k=None, normalized=True, weight=None, endpoints=False, seed=None):
        if k == len(G):
            k = None
        sampled = None if k is None else seed.sample(list(G.nodes), k)
        sources = list(range(len(G))) if k is None else [G.index[v] for v in sampled]
        if weight is None:
            raw = kernels.betweenness(G.offs, G.tgts, G.roffs, G.rtgts, sources, endpoints)
        else:
            raw = kernels.betweenness_weighted(G.offs, G.tgts, G.weights(weight)[0], sources, endpoints)
        return _rescale(dict(zip(G.nodes, raw)), len(G), normalized=normalized, directed=G.is_directed(),
                        endpoints=endpoints, sampled_nodes=sampled)

    @staticmethod
    def closeness_centrality(G, u=None, distance=None, wf_improved=True, *, sp=None):
        if u is not None and u not in G:
            raise nx.NodeNotFound(f"Source {u} is not in G")
        # networkx measures distance *to* each node: on a directed graph, BFS runs on the reverse.
        sources = list(range(len(G))) if u is None else [G.index[u]]
        if distance is None:
            out = kernels.closeness(G.roffs, G.rtgts, sources, wf_improved)
        else:
            wts, skip, _ = G.weights(distance, reverse=True)
            out = kernels.closeness_weighted(G.roffs, G.rtgts, wts, skip, sources, wf_improved)
            if out.pop():
                raise ValueError("Contradictory paths found:", "negative weights?")
        if u is not None:
            return out[0]
        return dict(zip(G.nodes, out))

    @staticmethod
    def triangles(G, nodes=None):
        tri = kernels.triangles(G.offs, G.tgts)
        if nodes is not None and nodes in G:
            return tri[G.index[nodes]]
        if nodes is None:
            return dict(zip(G.nodes, tri))
        return {v: tri[G.index[v]] for v in G.graph.nbunch_iter(nodes)}

    @staticmethod
    def clustering(G, nodes=None, weight=None):
        tri, deg = _clustering(G)
        single = nodes is not None and nodes in G
        if nodes is None:
            ids = range(len(G))
        else:
            ids = [G.index[v] for v in ([nodes] if single else G.graph.nbunch_iter(nodes))]
        c = {G.nodes[i]: 0 if tri[i] == 0 else 2 * tri[i] / (deg[i] * (deg[i] - 1)) for i in ids}
        return c[nodes] if single else c

    @staticmethod
    def average_clustering(G, nodes=None, weight=None, count_zeros=True):
        c = BackendInterface.clustering(G, nodes)
        c = c.values() if isinstance(c, dict) else [c]
        if not count_zeros:
            c = [v for v in c if abs(v) > 0]
        return sum(c) / len(c)

    @staticmethod
    def transitivity(G):
        if len(G) == 0:
            return 0
        tri, deg = _clustering(G)
        triangles = 2 * sum(tri)
        contri = sum(d * (d - 1) for d in deg)
        return 0 if triangles == 0 else triangles / contri

    @staticmethod
    def core_number(G):
        if any(v in G.tgts[G.offs[v]:G.offs[v + 1]] for v in range(len(G))):
            raise nx.NetworkXNotImplemented(
                "Input graph has self loops which is not permitted; "
                "Consider using G.remove_edges_from(nx.selfloop_edges(G)).")
        offs, tgts = G.both()
        return dict(zip(G.nodes, kernels.core_number(offs, tgts)))

    @staticmethod
    def connected_components(G):
        if G.is_directed():
            raise nx.NetworkXNotImplemented("not implemented for directed type")
        return _components(G)

    @staticmethod
    def number_connected_components(G):
        if G.is_directed():
            raise nx.NetworkXNotImplemented("not implemented for directed type")
        return len(kernels.components(G.offs, G.tgts)) - len(G) - 1 if len(G) else 0

    @staticmethod
    def single_source_shortest_path_length(G, source, cutoff=None):
        if source not in G:
            raise nx.NodeNotFound(f"Source {source} is not in G")
        return next(_lengths(G, [G.index[source]], cutoff))[1]

    @staticmethod
    def all_pairs_shortest_path_length(G, cutoff=None):
        return _all_pairs(G, cutoff)

    @staticmethod
    def square_clustering(G, nodes=None):
        single = nodes is not None and nodes in G
        vs = list(G.nodes) if nodes is None else [nodes] if single else list(G.graph.nbunch_iter(nodes))
        out = kernels.squares(G.offs, G.tgts, [G.index[v] for v in vs]) if vs else []
        c = {}
        for k, v in enumerate(vs):
            dm1, sq, potential = out[3 * k:3 * k + 3]
            c[v] = 0 if dm1 <= 0 or potential <= 0 else sq / potential  # networkx stores an int 0
        return c[nodes] if single else c


def _components(G):
    # networkx builds each component as a set in BFS order; adding the same nodes in the same order
    # gives a set that iterates (and prints) exactly as networkx's does.
    if not len(G):
        return
    flat = kernels.components(G.offs, G.tgts)
    n = len(G)
    starts = flat[n + 1:] + [n]
    nodes = G.nodes
    for a, b in zip(starts, starts[1:]):
        c = {nodes[flat[a]]}
        for i in range(a + 1, b):
            c.add(nodes[flat[i]])
        yield c


def _lengths(G, sources, cutoff):
    flat = kernels.bfs_lengths(G.offs, G.tgts, sources, float("inf") if cutoff is None else float(cutoff))
    nodes = G.nodes
    i = 0
    for s in sources:
        d = {}
        while flat[i] >= 0:
            d[nodes[flat[i]]] = flat[i + 1]
            i += 2
        i += 1
        yield nodes[s], d


def _all_pairs(G, cutoff, chunk=64):
    for a in range(0, len(G), chunk):
        yield from _lengths(G, list(range(a, min(a + chunk, len(G)))), cutoff)
