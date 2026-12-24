"""The backend graph: a NetworkX graph's structure as CSR arrays of node indexes."""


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
