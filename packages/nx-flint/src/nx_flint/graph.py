"""The backend graph: a NetworkX graph's structure as CSR arrays of node indexes."""
import math


def edge_weights(adj, nodes, attr, same_type=False):
    """Each edge's `attr` (default 1) in CSR order, as networkx's _weight_function reads it.

    Returns (weights, skip, why): skip marks edges whose weight is None; `why` says why the weights
    can't be used natively with networkx's exact results (None if they can): a weight that is not an
    int, float or bool, a NaN, ints whose sums could pass 2**53 (where floats stop being exact), or with
    same_type, a mix of ints and floats.
    """
    wts, skip, total, kinds = [], [], 0, set()
    for v in nodes:
        for d in adj[v].values():
            x = d.get(attr, 1)
            if x is None:
                wts.append(0.0)
                skip.append(True)
                continue
            if type(x) not in (int, float, bool):
                return None, None, f"edge weight {x!r} is not an int or a float"
            if type(x) is float and math.isnan(x):
                return None, None, "a NaN edge weight"
            kinds.add(float if type(x) is float else int)
            if type(x) is not float:
                total += abs(x)
            wts.append(float(x))
            skip.append(False)
    if total >= 2 ** 53:
        return None, None, "int edge weights too large for exact float sums"
    if same_type and len(kinds) > 1:
        return None, None, "a mix of int and float edge weights"
    return wts, skip, None


def _csr(adj, nodes, index):
    offs = [0]
    tgts = []
    for v in nodes:
        tgts.extend(map(index.__getitem__, adj[v]))
        offs.append(len(tgts))
    return offs, tgts


class FlintGraph:
    __networkx_backend__ = "flint"

    def __init__(self, G):
        self.graph = G
        self.nodes = list(G)
        self.index = {v: i for i, v in enumerate(self.nodes)}
        self.offs, self.tgts = _csr(G._adj, self.nodes, self.index)
        if G.is_directed():
            self.roffs, self.rtgts = _csr(G._pred, self.nodes, self.index)
        else:
            self.roffs, self.rtgts = self.offs, self.tgts

    def is_directed(self):
        return self.graph.is_directed()

    def is_multigraph(self):
        return self.graph.is_multigraph()

    def __len__(self):
        return len(self.nodes)

    def __contains__(self, v):
        try:
            return v in self.index
        except TypeError:
            return False

    def __iter__(self):
        return iter(self.nodes)

    def weights(self, attr, reverse=False):
        """edge_weights for this graph's out-edges (or in-edges with reverse=True)."""
        G = self.graph
        return edge_weights(G._pred if reverse and G.is_directed() else G._adj, self.nodes, attr)

    def both(self):
        """Every node's in- and out-neighbours (one list for an undirected graph), as networkx.all_neighbors."""
        if not self.is_directed():
            return self.offs, self.tgts
        offs, tgts = [0], []
        for v in range(len(self.nodes)):
            tgts.extend(self.rtgts[self.roffs[v]:self.roffs[v + 1]])
            tgts.extend(self.tgts[self.offs[v]:self.offs[v + 1]])
            offs.append(len(tgts))
        return offs, tgts

    def degrees_without_selfloops(self):
        return [self.offs[v + 1] - self.offs[v] - (v in self.tgts[self.offs[v]:self.offs[v + 1]])
                for v in range(len(self.nodes))]
