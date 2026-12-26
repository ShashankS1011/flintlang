<p align="center">
  <a href="https://okarin1511.github.io/flintlang/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.svg">
      <img src="docs/logo-light.svg" alt="Flint" width="232" height="72">
    </picture>
  </a>
</p>

<h3 align="center">Your Python, at native speed. Same code, same answers.</h3>

<p align="center">
  <a href="https://github.com/okarin1511/flintlang/actions/workflows/ci.yml"><img src="https://github.com/okarin1511/flintlang/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-macOS%20(Linux%20in%20review)-lightgrey" alt="macOS; Linux support in review">
  <img src="https://img.shields.io/badge/status-v0.1%2C%20early-orange" alt="v0.1">
</p>

<p align="center">
  <a href="https://okarin1511.github.io/flintlang/"><b>Website</b></a> &nbsp;|&nbsp;
  <a href="packages/flint/src/flintlang/FLINT.md"><b>Language reference</b></a> &nbsp;|&nbsp;
  <a href="packages/nx-flint/README.md"><b>nx-flint</b></a> &nbsp;|&nbsp;
  <a href="https://github.com/okarin1511/flintlang/issues"><b>Issues</b></a> &nbsp;|&nbsp;
  <a href="CONTRIBUTING.md"><b>Contributing</b></a>
</p>

Flint is a compiler for Python. It turns ordinary Python into native code through C++, and anything
it can't compile exactly keeps running in CPython. You don't learn a new language or add annotations,
and you never get a different answer: **any difference from what Python prints is a bug.**

The first thing built on it is **nx-flint**, a backend that makes [NetworkX](https://networkx.org)
**6–52x faster on its expensive algorithms**, with results identical to NetworkX's bit for bit.

```python
import networkx as nx

nx.closeness_centrality(G, backend="flint")   # one call
nx.config.backend_priority = ["flint"]         # or every supported call, no other changes
```

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/speedup-dark.svg">
    <img src="docs/speedup-light.svg" alt="nx-flint speedup over NetworkX on the SNAP facebook and astro-ph graphs: closeness 39x and 42x, betweenness 34x and 37x, weighted betweenness 30x and 33x, clustering 52x and 27x, transitivity 49x and 27x, square_clustering 12x and 14x, triangles 10x and 6x, core_number 6x and 6x" width="760">
  </picture>
</p>

On the 19k-node astro-ph collaboration graph, `closeness_centrality` goes from **7 minutes to 10 seconds**.

## What's new

| Change | What it means |
|---|---|
| **Python-exact ints** | Native ints never wrap. `**`, `<<`, `//`, `%`, `int()` and `math` are checked, and an int past 64 bits reruns the program in CPython before any output is seen. |
| **Python-exact floats** | `round(2.675, 2)` is `2.67`, `int / int` and int-vs-float compares are correctly rounded, `math` raises Python's errors, and `sum()` is CPython's compensated sum. |
| **Python-exact text and containers** | `bytes` is its own type, non-ASCII text stays in CPython, sets use CPython's own hash table (so they print in the same order), and `heapq` builds the same heap list. |
| **Weighted nx-flint** | `betweenness_centrality(weight=)` and `closeness_centrality(distance=)` run Dijkstra natively, settling nodes in NetworkX's order: 29–33x, identical results. |
| **More algorithms** | `connected_components`, `single_source_` and `all_pairs_shortest_path_length`, `square_clustering`, with the same iteration order and value types as NetworkX. |
| **Loop outlining** | A function that can't compile whole (a `try`, a class, a library call) no longer keeps its hot loops in Python: each safe loop compiles on its own. 0.267s to 0.055s on the outlining benchmark. |
| **`flintlang.freeze()`** | A big read-only argument to a `@jit` function stays native between calls: 181.3 µs to 51.9 µs per call on the [#8](https://github.com/okarin1511/flintlang/issues/8) repro. |
| **Faster restarts** | `flint run` remembers what compiled last time and skips the analysis: 31.2 ms to 23.4 ms on the [#9](https://github.com/okarin1511/flintlang/issues/9) repro. |

## Why Flint

- **Python is what AI agents write best.** In our benchmark of Claude writing six CPU-heavy tasks in
  each language, it used fewer output tokens writing Flint than writing Python (367 vs 438 median), and
  the result ran within **1.7x of the fastest language**. Plain Python was **12.9x** behind.
- **Nothing to rewrite.** Flint reads Python with Python's own parser and infers the types from how
  values are used. A Flint program is a Python program.
- **Nothing breaks.** Classes, exceptions, numpy and every other library keep running in CPython.
  Flint only takes over the code it can prove gives the same result.

## How it works

```mermaid
flowchart LR
    A[your .py] --> B{fits the typed subset?}
    B -- yes --> C[one native binary]
    B -- no --> D[CPython runs it]
    D --> E[each function with a loop compiles natively on its first call, for the types it gets]
    D --> G[a function that can't compile: its safe loops compile on their own]
    E -- "an int past 64 bits, non-ASCII text, a mutated argument" --> F[that call runs in Python]
```

- **Whole programs** that fit the typed subset compile to one binary (C++ via clang, about 0.3s, cached).
- **Hybrid mode** handles every other program: CPython runs it, and each function with a loop is
  compiled to a CPython extension the first time it's called, specialised to the argument types it
  actually receives.
- **Loop outlining:** when a function has to stay in Python, each outermost loop that can move without
  changing behaviour is compiled as its own function. `FLINT_REPORT=1` shows `main: loop at line N`.
- **Libraries** mark their hot functions with `@flintlang.jit`. That's how nx-flint works: its
  [kernels](packages/nx-flint/src/nx_flint/kernels.py) are plain Python that follows NetworkX's
  algorithms step for step. `flintlang.freeze(xs)` keeps a large read-only argument native between calls.
- **Browsers:** `flint build --web` compiles the same code to WebAssembly.

## Try it

You need macOS with the Xcode command line tools (`clang++`) and [uv](https://docs.astral.sh/uv/).
Linux support is in review ([#11](https://github.com/okarin1511/flintlang/pull/11)).

```bash
git clone https://github.com/okarin1511/flintlang && cd flintlang
make setup        # a .venv with flintlang and nx-flint installed
make test         # Flint, nx-flint, and NetworkX's own test suite on the flint backend
make bench-nx     # reproduces the chart above (downloads two SNAP graphs once)
```

Run your own code:

```bash
.venv/bin/flint run app.py                # compiles what it can, runs the rest in CPython
FLINT_REPORT=1 .venv/bin/flint run app.py # shows which functions and loops ran natively, and why not
.venv/bin/flint build app.py -o app       # a standalone binary, if the whole program fits
.venv/bin/flint init                      # make Claude Code write Flint in this project
```

Or speed up one function in a library:

```python
from flintlang import jit

@jit
def total(xs: list[int]) -> int:
    s = 0
    for x in xs:
        s += x * x
    return s
```

A large read-only argument passed on every call can be wrapped once in `flintlang.freeze(xs)` (an
immutable tuple): its native form is built on the first call and reused after that.

### Use it from Claude Code

```bash
uv tool install "git+https://github.com/okarin1511/flintlang#subdirectory=packages/flint"  # flint on PATH
claude plugin install flint --marketplace okarin1511/flintlang                               # every project
```

The plugin makes Claude run the Python it writes with `flint run`, without being asked. On 20 broad
prompts it did so 40 times out of 40, against 0 out of 20 without the plugin ([adoption/RESULTS.md](adoption/RESULTS.md)).
In Claude Code itself: `/plugin install flint --marketplace okarin1511/flintlang`. For a single
project, `flint init` instead.

## nx-flint in detail

<details>
<summary>Full benchmark table</summary>

Real graphs from [SNAP](https://snap.stanford.edu/data/), Apple M-series. Times include converting
the graph, and every row checks that the result equals NetworkX's. Timings vary by about 10% between runs.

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

</details>

- **Implemented:** `betweenness_centrality` and `closeness_centrality` (unweighted and weighted),
  `triangles`, `clustering`, `average_clustering`, `transitivity`, `square_clustering`, `core_number`,
  `connected_components`, `number_connected_components`, `single_source_shortest_path_length`,
  `all_pairs_shortest_path_length`.
- **Declined, so NetworkX runs them itself:** multigraphs, directed clustering, weight functions,
  non-numeric or NaN weights, and closeness over mixed int and float weights. These are still
  correct, just not faster.
- **Not included: `pagerank`.** NetworkX computes it with scipy sparse products; matching those bit
  for bit would mean reproducing scipy's and numpy's summation order, and approximately equal is not
  acceptable.
- **Checked against NetworkX's own tests:** its test files for these algorithms pass with every graph
  routed to this backend (211 passed, `make test-nx-upstream`).

## Honest limits

- **One variable holding both an int and a float.** Every variable has one type in compiled code, so
  `x = 0` followed later by `x += 0.5` makes `x` a float throughout: printing it before that line
  shows `0.0` where Python shows `0`. This is the biggest known difference from CPython.
- **macOS only so far.** CI runs on macOS; Linux support and a Linux CI matrix are in review
  ([#11](https://github.com/okarin1511/flintlang/pull/11)).
- **The compiled subset is small:** no classes, exceptions, generators or nested functions natively.
  Code that uses them runs in CPython: correct, but not faster. Loop outlining still compiles the
  loops around them.
- **Big ints and non-ASCII text run in CPython.** Native ints are 64-bit and native strings are ASCII.
  `flint run` notices and reruns the program in CPython before any output is seen; a standalone
  `flint build` binary stops with an `OverflowError` instead of printing a wrong number.
- **Sets of strings iterate in an order of their own.** CPython's string-set order changes on every
  run anyway (hash randomisation); sets of ints, floats and tuples match CPython exactly.
- **The first call compiles,** which takes a few seconds per kernel. Builds are cached in `~/.cache/flint`.
- **Not on PyPI yet.** Install from source as above.

## Contributing

Issues labelled [good first issue](https://github.com/okarin1511/flintlang/labels/good%20first%20issue)
are scoped, with acceptance tests. **Comment on an issue to claim it and wait to be assigned before you
start.** The rule for every change: if `flint run` and `python3` print different things, that's a bug.

- [CONTRIBUTING.md](CONTRIBUTING.md): setup, how the tests work, adding a NetworkX algorithm
- [GOVERNANCE.md](GOVERNANCE.md): how decisions are made and what every pull request must meet
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md) (report vulnerabilities privately)

```
packages/flint      the compiler: compiler.py, hybrid.py, outline.py, runtime/*.h, tests/, examples/
packages/nx-flint   the NetworkX backend: src/nx_flint, tests/, bench/
site/               the project website (deployed to GitHub Pages)
docs/               README assets (make_chart.py draws the chart from the table)
```

Licensed under [Apache-2.0](LICENSE).
