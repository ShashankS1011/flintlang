# nx-flint

A [NetworkX backend](https://networkx.org/documentation/stable/reference/backends.html) whose algorithms
run as native code compiled by Flint. Results are identical to NetworkX's, bit for bit.

```python
import networkx as nx
nx.betweenness_centrality(G, backend="flint")      # one call
nx.config.backend_priority = ["flint"]              # or every supported call, no code changes
```

Calls it can't serve exactly (multigraphs, weighted or directed clustering, closeness with a mix of int
and float distances, weights that are not plain numbers) are declined and NetworkX runs them.

## Speed

Apple M-series, real graphs from SNAP, times include converting the graph (`make bench-nx`):

| | facebook (4k nodes, 88k edges) | | | astro-ph (19k nodes, 198k edges) | | |
|---|---:|---:|---:|---:|---:|---:|
| | networkx | nx-flint | | networkx | nx-flint | |
| betweenness_centrality (k=300) | 3.24s | 0.095s | **34x** | 21.75s | 0.585s | **37x** |
| closeness_centrality | 15.78s | 0.403s | **39x** | 423.41s | 10.05s | **42x** |
| betweenness_centrality (k=300, weight=) | 14.07s | 0.475s | **30x** | 62.40s | 1.92s | **33x** |
| closeness_centrality (distance=) | 167.95s | 5.85s | **29x** | | | |
| clustering | 0.95s | 0.018s | **52x** | 1.56s | 0.058s | **27x** |
| transitivity | 0.96s | 0.020s | **49x** | 1.58s | 0.059s | **27x** |
| triangles | 0.17s | 0.018s | 10x | 0.28s | 0.050s | 6x |
| core_number | 0.04s | 0.007s | 6x | 0.22s | 0.038s | 6x |
| square_clustering | 1.72s | 0.147s | **12x** | 7.06s | 0.512s | **14x** |
| all_pairs_shortest_path_length | 11.37s | 1.52s | **7x** | | | |
| connected_components | 0.00s | 0.006s | (conversion) | 0.02s | 0.028s | (conversion) |

## How

`kernels.py` is plain Python over CSR arrays, following NetworkX's algorithms step for step, marked
`@flintlang.jit`. On first call Flint compiles each kernel to a CPython extension for the argument
types it sees (cached on disk). `interface.py` converts graphs and reuses NetworkX's own helpers
(rescaling, sampling) so the semantics stay NetworkX's.

## Tests

`make test-nx-flint` compares every function with NetworkX on varied graphs. `make test-nx-upstream`
runs NetworkX's own test files for these algorithms with every graph routed to this backend
(211 pass; 78 of those calls use multigraphs, weighted or directed clustering, or `sp=`, and are
handed back to NetworkX).

Weighted shortest paths mirror `_single_source_dijkstra_path_basic` and `_dijkstra_multisource`
literally, including heap entries carrying a counter, so nodes settle in NetworkX's order; closeness
sums the distances with CPython's own `sum()`.
