# NetworkX's own betweenness-centrality hot path, copied verbatim from
# networkx/algorithms/centrality/betweenness.py (3.7), run on a plain
# adjacency dict and checked against networkx itself.
import sys
import time
from collections import deque

import networkx as nx


def _single_source_shortest_path_basic(G, s):
    S = []
    P = {}
    for v in G:
        P[v] = []
    sigma = dict.fromkeys(G, 0.0)  # sigma[v]=0 for v in G
    D = {}
    sigma[s] = 1.0
    D[s] = 0
    Q = deque([s])
    while Q:  # use BFS to find shortest paths
        v = Q.popleft()
        S.append(v)
        Dv = D[v]
        sigmav = sigma[v]
        for w in G[v]:
            if w not in D:
                Q.append(w)
                D[w] = Dv + 1
            if D[w] == Dv + 1:  # this is a shortest path, count paths
                sigma[w] += sigmav
                P[w].append(v)  # predecessors
    return S, P, sigma, D


def _accumulate_basic(betweenness, S, P, sigma, s):
    delta = dict.fromkeys(S, 0)
    while S:
        w = S.pop()
        coeff = (1 + delta[w]) / sigma[w]
        for v in P[w]:
            delta[v] += sigma[v] * coeff
        if w != s:
            betweenness[w] += delta[w]
    return betweenness, delta


def betweenness(G):
    # networkx.betweenness_centrality's loop over sources, unnormalized and undirected
    bc = dict.fromkeys(G, 0.0)
    for s in G:
        S, P, sigma, _ = _single_source_shortest_path_basic(G, s)
        bc, _ = _accumulate_basic(bc, S, P, sigma, s)
    for v in bc:
        bc[v] *= 0.5
    return bc


n = int(sys.argv[1]) if len(sys.argv) > 1 else 2000
graph = nx.barabasi_albert_graph(n, 5, seed=1)
adj = {v: list(graph[v]) for v in graph}

t = time.time()
ours = betweenness(adj)
ours_s = time.time() - t

if "--only-flint" in sys.argv:
    print(f"this code {ours_s:.2f}s")
    sys.exit(0)

t = time.time()
ref = nx.betweenness_centrality(graph, normalized=False)
ref_s = time.time() - t

err = max(abs(ours[v] - ref[v]) for v in graph)
print(f"nodes {n} edges {graph.number_of_edges()}  max abs diff vs networkx {err:.2e}")
print(f"networkx {ref_s:.2f}s   this code {ours_s:.2f}s   speedup {ref_s / ours_s:.1f}x")
