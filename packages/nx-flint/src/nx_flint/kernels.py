"""Graph kernels over CSR arrays, compiled natively by Flint on first call.

A graph arrives as `offs` (n + 1 offsets) and `tgts` (neighbour indexes): node v's neighbours are
tgts[offs[v]:offs[v + 1]]. Each kernel follows NetworkX's own algorithm step for step, so the
floating-point operations happen in the same order and results match NetworkX exactly.
"""
import heapq

from flintlang import jit


@jit
def betweenness(offs: list[int], tgts: list[int], roffs: list[int], rtgts: list[int],
                sources: list[int], endpoints: bool) -> list[float]:
    # Brandes, as networkx's _single_source_shortest_path_basic + _accumulate_basic/_endpoints.
    # Predecessors of w are its in-neighbours one level closer to s (roffs/rtgts: the reverse graph).
    n = len(offs) - 1
    bc = [0.0] * n
    sigma = [0.0] * n
    delta = [0.0] * n
    dist = [-1] * n
    order = [0] * n
    for s in sources:
        dist[s] = 0
        sigma[s] = 1.0
        order[0] = s
        head = 0
        tail = 1
        while head < tail:
            v = order[head]
            head += 1
            dv = dist[v] + 1
            sv = sigma[v]
            for i in range(offs[v], offs[v + 1]):
                w = tgts[i]
                if dist[w] < 0:
                    dist[w] = dv
                    order[tail] = w
                    tail += 1
                if dist[w] == dv:
                    sigma[w] += sv
        if endpoints:
            bc[s] += tail - 1
        j = tail - 1
        while j >= 0:
            w = order[j]
            j -= 1
            if w == s:
                continue
            coeff = (1 + delta[w]) / sigma[w]
            dw = dist[w] - 1
            for i in range(roffs[w], roffs[w + 1]):
                v = rtgts[i]
                if dist[v] == dw:
                    delta[v] += sigma[v] * coeff
            if endpoints:
                bc[w] += delta[w] + 1
            else:
                bc[w] += delta[w]
        for i in range(tail):
            w = order[i]
            dist[w] = -1
            sigma[w] = 0.0
            delta[w] = 0.0
    return bc


@jit
def closeness(offs: list[int], tgts: list[int], sources: list[int], wf_improved: bool) -> list[float]:
    # networkx.closeness_centrality with unweighted BFS distances.
    n = len(offs) - 1
    out = [0.0] * len(sources)
    dist = [-1] * n
    order = [0] * n
    for k in range(len(sources)):
        s = sources[k]
        dist[s] = 0
        order[0] = s
        head = 0
        tail = 1
        totsp = 0
        while head < tail:
            v = order[head]
            head += 1
            totsp += dist[v]
            for i in range(offs[v], offs[v + 1]):
                w = tgts[i]
                if dist[w] < 0:
                    dist[w] = dist[v] + 1
                    order[tail] = w
                    tail += 1
        c = 0.0
        if totsp > 0 and n > 1:
            c = (tail - 1.0) / totsp
            if wf_improved:
                c *= (tail - 1.0) / (n - 1)
        out[k] = c
        for i in range(tail):
            dist[order[i]] = -1
    return out


@jit
def triangles(offs: list[int], tgts: list[int]) -> list[int]:
    # Triangles through each node of an undirected simple graph; self-loops are ignored.
    n = len(offs) - 1
    tri = [0] * n
    mark = [-1] * n
    for v in range(n):
        for i in range(offs[v], offs[v + 1]):
            mark[tgts[i]] = v
        for i in range(offs[v], offs[v + 1]):
            u = tgts[i]
            if u <= v:
                continue
            for j in range(offs[u], offs[u + 1]):
                w = tgts[j]
                if w > u and mark[w] == v:
                    tri[v] += 1
                    tri[u] += 1
                    tri[w] += 1
    return tri


@jit
def core_number(offs: list[int], tgts: list[int]) -> list[int]:
    # Batagelj-Zaversnik bin sort, the algorithm networkx.core_number uses.
    n = len(offs) - 1
    deg = [0] * n
    md = 0
    for v in range(n):
        deg[v] = offs[v + 1] - offs[v]
        if deg[v] > md:
            md = deg[v]
    start = [0] * (md + 2)
    for v in range(n):
        start[deg[v] + 1] += 1
    for d in range(1, md + 2):
        start[d] += start[d - 1]
    pos = [0] * n
    vert = [0] * n
    fill = start[:]
    for v in range(n):
        pos[v] = fill[deg[v]]
        vert[pos[v]] = v
        fill[deg[v]] += 1
    for i in range(n):
        v = vert[i]
        for k in range(offs[v], offs[v + 1]):
            u = tgts[k]
            if deg[u] > deg[v]:
                du = deg[u]
                pu = pos[u]
                pw = start[du]
                w = vert[pw]
                if u != w:
                    pos[u] = pw
                    vert[pu] = w
                    pos[w] = pu
                    vert[pw] = u
                start[du] += 1
                deg[u] -= 1
    return deg


@jit
def betweenness_weighted(offs: list[int], tgts: list[int], wts: list[float], sources: list[int],
                         endpoints: bool) -> list[float]:
    # Brandes with Dijkstra, as networkx's _single_source_dijkstra_path_basic + _accumulate_basic/_endpoints,
    # including its quirks (sigma[s] doubles on the first pop; an edge into an already-settled node at an
    # equal distance still counts as a path). Heap entries carry a counter, so the pop order is networkx's.
    n = len(offs) - 1
    bc = [0.0] * n
    sigma = [0.0] * n
    delta = [0.0] * n
    seen = [0.0] * n
    has_seen = [False] * n
    done = [False] * n
    preds: list[list[int]] = [[] for _ in range(n)]
    order = [0] * n
    for s in sources:
        sigma[s] = 1.0
        seen[s] = 0.0
        has_seen[s] = True
        q: list[tuple[float, int, int, int]] = []
        c = 0
        heapq.heappush(q, (0.0, c, s, s))
        c += 1
        ns = 0
        while q:
            dist, _, pred, v = heapq.heappop(q)
            if done[v]:
                continue
            sigma[v] += sigma[pred]
            order[ns] = v
            ns += 1
            done[v] = True
            for i in range(offs[v], offs[v + 1]):
                w = tgts[i]
                vw = dist + wts[i]
                if not done[w] and (not has_seen[w] or vw < seen[w]):
                    seen[w] = vw
                    has_seen[w] = True
                    heapq.heappush(q, (vw, c, v, w))
                    c += 1
                    sigma[w] = 0.0
                    preds[w].clear()
                    preds[w].append(v)
                elif vw == seen[w]:
                    sigma[w] += sigma[v]
                    preds[w].append(v)
        if endpoints:
            bc[s] += ns - 1
        j = ns - 1
        while j >= 0:
            w = order[j]
            j -= 1
            coeff = (1 + delta[w]) / sigma[w]
            for v in preds[w]:
                delta[v] += sigma[v] * coeff
            if w != s:
                if endpoints:
                    bc[w] += delta[w] + 1
                else:
                    bc[w] += delta[w]
        for i in range(ns):
            w = order[i]
            sigma[w] = 0.0
            delta[w] = 0.0
            done[w] = False
            has_seen[w] = False
            preds[w].clear()
    return bc


@jit
def closeness_weighted(offs: list[int], tgts: list[int], wts: list[float], skip: list[bool], sources: list[int],
                       wf_improved: bool) -> list[float]:
    # networkx.closeness_centrality(distance=...): _dijkstra_multisource from each source, summing the
    # distances in the order nodes are settled. An edge whose weight is None is skipped. The result has one
    # extra entry, 1.0 if a negative weight made networkx raise "Contradictory paths found". The weights
    # are all ints or all floats (mixed, networkx's sum would switch from int to float arithmetic midway).
    n = len(offs) - 1
    out = [0.0] * (len(sources) + 1)
    dist = [0.0] * n
    seen = [0.0] * n
    has_seen = [False] * n
    done = [False] * n
    order = [0] * n
    for k in range(len(sources)):
        s = sources[k]
        seen[s] = 0.0
        has_seen[s] = True
        q: list[tuple[float, int, int]] = []
        c = 0
        heapq.heappush(q, (0.0, c, s))
        c += 1
        ns = 0
        settled = []
        while q:
            dv, _, v = heapq.heappop(q)
            if done[v]:
                continue
            dist[v] = dv
            done[v] = True
            order[ns] = v
            ns += 1
            settled.append(dv)
            for i in range(offs[v], offs[v + 1]):
                if skip[i]:
                    continue
                u = tgts[i]
                vu = dv + wts[i]
                if done[u]:
                    if vu < dist[u]:
                        out[len(sources)] = 1.0
                        return out
                elif not has_seen[u] or vu < seen[u]:
                    seen[u] = vu
                    has_seen[u] = True
                    heapq.heappush(q, (vu, c, u))
                    c += 1
        totsp = sum(settled)  # networkx: sum(dist.values()), in settling order, with CPython's float sum
        cl = 0.0
        if totsp > 0.0 and n > 1:
            cl = (ns - 1.0) / totsp
            if wf_improved:
                cl *= (ns - 1.0) / (n - 1)
        out[k] = cl
        for i in range(ns):
            w = order[i]
            done[w] = False
            has_seen[w] = False
    return out


@jit
def components(offs: list[int], tgts: list[int]) -> list[int]:
    # networkx.connected_components: _plain_bfs from each unseen node, in node order. Returns the nodes in
    # the order each component's BFS adds them, then, after a -1, where each component starts.
    n = len(offs) - 1
    seen = [False] * n
    order = [0] * n
    starts = []
    tail = 0
    for s in range(n):
        if seen[s]:
            continue
        starts.append(tail)
        seen[s] = True
        order[tail] = s
        tail += 1
        head = tail - 1
        while head < tail:
            v = order[head]
            head += 1
            for i in range(offs[v], offs[v + 1]):
                w = tgts[i]
                if not seen[w]:
                    seen[w] = True
                    order[tail] = w
                    tail += 1
    return order + [-1] + starts


@jit
def bfs_lengths(offs: list[int], tgts: list[int], sources: list[int], cutoff: float) -> list[int]:
    # networkx._single_shortest_path_length from each source: per source, the reached nodes in the order
    # networkx yields them, each followed by its level, then -1.
    n = len(offs) - 1
    level_of = [-1] * n
    order = [0] * n
    out = []
    for s in sources:
        level_of[s] = 0
        order[0] = s
        tail = 1
        head = 0
        level = 0
        out.append(s)
        out.append(0)
        while head < tail and cutoff > level:
            level += 1
            end = tail
            while head < end:
                v = order[head]
                head += 1
                for i in range(offs[v], offs[v + 1]):
                    w = tgts[i]
                    if level_of[w] < 0:
                        level_of[w] = level
                        order[tail] = w
                        tail += 1
                        out.append(w)
                        out.append(level)
        out.append(-1)
        for i in range(tail):
            level_of[order[i]] = -1
    return out


@jit
def squares(offs: list[int], tgts: list[int], nodes: list[int]) -> list[int]:
    # networkx.square_clustering's integer counts for each node v (neighbour sets exclude self-loops):
    # [degree - 1, squares, potential] per node; networkx divides squares / potential in Python.
    n = len(offs) - 1
    deg = [0] * n
    for v in range(n):
        for i in range(offs[v], offs[v + 1]):
            if tgts[i] != v:
                deg[v] += 1
    inv = [False] * n
    mark = [-1] * n
    out = []
    for v in nodes:
        dm1 = deg[v] - 1
        if dm1 <= 0:
            out.append(dm1)
            out.append(0)
            out.append(0)
            continue
        for i in range(offs[v], offs[v + 1]):
            if tgts[i] != v:
                inv[tgts[i]] = True
        uw_degrees = 0
        uw_count = deg[v] * dm1
        tri = 0
        sq = 0
        two = []
        for i in range(offs[v], offs[v + 1]):
            u = tgts[i]
            if u == v:
                continue
            uw_degrees += deg[u] * dm1
            p2 = 0
            for j in range(offs[u], offs[u + 1]):
                x = tgts[j]
                if x == u:
                    continue
                if inv[x]:
                    p2 += 1
                elif x != v and mark[x] != v:
                    mark[x] = v
                    two.append(x)
            tri += p2
            sq += p2 * (p2 - 1)
        for x in two:
            p2 = 0
            for j in range(offs[x], offs[x + 1]):
                y = tgts[j]
                if y != x and inv[y]:
                    p2 += 1
            sq += p2 * (p2 - 1)
        sq //= 2
        out.append(dm1)
        out.append(sq)
        out.append(uw_degrees - uw_count - tri - sq)
        for i in range(offs[v], offs[v + 1]):
            inv[tgts[i]] = False
    return out
