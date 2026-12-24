"""The NetworkX backend interface: algorithms Flint runs natively, with NetworkX's exact results.

Anything unsupported (weights, multigraphs, directed clustering) is declined in `can_run`, and
NetworkX runs its own implementation instead.
"""
import networkx as nx
from networkx.algorithms.centrality.betweenness import _rescale

from nx_flint import kernels
from nx_flint.graph import FlintGraph


def _unsupported(name, args, kwargs):
    """Why this call can't run here, or None."""
    G = args[0] if args else kwargs.get("G")
    if getattr(G, "is_multigraph", lambda: False)():
        return "multigraphs are not supported"
    for key in ("weight", "distance"):
        if kwargs.get(key) is not None:
            return f"{key}= is not supported"
    if name == "betweenness_centrality" and len(args) > 3 and args[3] is not None:
        return "weight= is not supported"
    if name in ("clustering", "average_clustering") and len(args) > 2 and args[2] is not None:
        return "weight= is not supported"
    if name == "closeness_centrality" and (len(args) > 2 and args[2] is not None or kwargs.get("sp") is not None):
        return "distance= and sp= are not supported"
    if name in ("clustering", "average_clustering", "transitivity") and G.is_directed():
        return "directed graphs are not supported"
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
        raw = kernels.betweenness(G.offs, G.tgts, G.roffs, G.rtgts, sources, endpoints)
        return _rescale(dict(zip(G.nodes, raw)), len(G), normalized=normalized, directed=G.is_directed(),
                        endpoints=endpoints, sampled_nodes=sampled)

    @staticmethod
    def closeness_centrality(G, u=None, distance=None, wf_improved=True, *, sp=None):
        if u is not None and u not in G:
            raise nx.NodeNotFound(f"Source {u} is not in G")
        # networkx measures distance *to* each node: on a directed graph, BFS runs on the reverse.
        sources = list(range(len(G))) if u is None else [G.index[u]]
        out = kernels.closeness(G.roffs, G.rtgts, sources, wf_improved)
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
