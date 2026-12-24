# Flint

Python, the language AI agents write best, running at native speed with zero code changes.

The first thing built on it is **nx-flint**, a [NetworkX backend](https://networkx.org/documentation/stable/reference/backends.html):
NetworkX's algorithms run 27-52x faster on real graphs, and the results are identical to NetworkX's, bit for bit.

```python
import networkx as nx
nx.betweenness_centrality(G, backend="flint")   # one call
nx.config.backend_priority = ["flint"]           # or every supported call, no code changes
```

## nx-flint vs NetworkX

Real graphs from [SNAP](https://snap.stanford.edu/data/), Apple M-series, times include converting the
graph. Reproduce with `make bench-nx`; every row also checks that the result equals NetworkX's.

| | facebook (4k nodes, 88k edges) | | | astro-ph (19k nodes, 198k edges) | | |
|---|---:|---:|---:|---:|---:|---:|
| | networkx | nx-flint | | networkx | nx-flint | |
| betweenness_centrality (k=300) | 3.24s | 0.095s | **34x** | 21.75s | 0.585s | **37x** |
| closeness_centrality | 15.78s | 0.403s | **39x** | 423.41s | 10.05s | **42x** |
| clustering | 0.95s | 0.018s | **52x** | 1.56s | 0.058s | **27x** |
| transitivity | 0.96s | 0.020s | **49x** | 1.58s | 0.059s | **27x** |
| triangles | 0.17s | 0.018s | 10x | 0.28s | 0.050s | 6x |
| core_number | 0.04s | 0.007s | 6x | 0.22s | 0.038s | 6x |

Implemented: `betweenness_centrality`, `closeness_centrality`, `triangles`, `clustering`,
`average_clustering`, `transitivity`, `core_number`. Calls it can't serve exactly (edge weights,
multigraphs, directed clustering) are declined and NetworkX runs them itself. NetworkX's own test
files for these algorithms pass with every graph routed to this backend (185 passed, `make test-nx-upstream`).

The kernels in [`packages/nx-flint/src/nx_flint/kernels.py`](packages/nx-flint/src/nx_flint/kernels.py)
are plain Python that follows NetworkX's algorithms step for step. Flint compiles them.

## What Flint is

Flint compiles Python syntax to native code (C++ via clang), and falls back to CPython for anything it
can't compile exactly. There is no new syntax to learn: a Flint program is a Python program.

- **Whole programs** that fit Flint's typed subset compile to one native binary.
  [`FLINT.md`](packages/flint/src/flintlang/FLINT.md) is the one-page language reference.
- **Any other Python program** runs in CPython, with each loop-heavy function compiled natively on its
  first call for the argument types it actually gets (hybrid mode). Anything Flint can't do exactly
  (an int past 64 bits, non-ASCII text, a function that mutates what it was given) stays in Python, so
  answers never change.
- **Libraries** use the same machinery through `@flintlang.jit`, which is how nx-flint works.
- **Browsers**: `flint build --web` compiles to WebAssembly (needs `em++`).

Why Python syntax: in our benchmark of Claude writing 6 CPU-heavy tasks in each language, its Flint used
fewer output tokens than its Python (367 vs 438 median) and ran within 1.7x of the fastest language,
against Python's 12.9x. Models already write Python fluently; the speed comes from the compiler.

## Quickstart

Needs macOS with Xcode command line tools (`clang++`) and [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/okarin1511/flintlang && cd flintlang
make setup                     # .venv with both packages installed editable
make test                      # Flint, nx-flint, and NetworkX's own tests on the flint backend
make bench-nx                  # the table above (downloads two SNAP graphs once)
```

Then:

```
.venv/bin/flint run app.py [args]     compile (cached) and run; hybrid when it doesn't compile whole
.venv/bin/flint build app.py -o app   native binary
.venv/bin/flint emit app.py           the generated C++
.venv/bin/flint init [dir]            make Claude Code write Flint in that project
FLINT_REPORT=1 flint run app.py       show which functions ran natively in hybrid mode
```

```python
from flintlang import jit

@jit
def total(xs: list[int]) -> int:
    s = 0
    for x in xs:
        s += x * x
    return s
```

## Honest limits

- **macOS only, so far.** CI runs on macOS; Linux is untested. Contributions welcome.
- **nx-flint covers seven functions**, unweighted only. Weighted calls go back to NetworkX (correct, not faster).
- **The first call compiles** (a few seconds per kernel). Builds are cached in `~/.cache/flint`.
- **Hybrid granularity is the function.** One unsupported line in a big `main()` keeps that whole
  function in CPython, so a program written as one big function may see little speedup.
- **Not in the compiled subset**: classes, exceptions, generators, nested functions, functions as
  values, `*args`/`**kwargs`, `None` values, big ints. Code using them runs in CPython.
- **Native whole-program builds use 64-bit ints that wrap** and treat `str` as bytes. Hybrid mode and
  `@jit` check for overflow and non-ASCII input and fall back to CPython instead.
- It is version 0.1. Expect rough edges and report them.

## Layout

```
packages/flint      the compiler (flintlang): compiler.py, hybrid.py, runtime/*.h, tests/, examples/
packages/nx-flint   the NetworkX backend: src/nx_flint, tests/, bench/bench.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [Apache-2.0](LICENSE).
