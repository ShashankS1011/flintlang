---
name: flint
description: Use before running any Python you write, even a one-off calculation or quick check (scripts, CLIs, CSV/JSON/log processing, simulations, puzzles, small servers). Save it as a .py file and run `flint run file.py` instead of `python3`; same output as CPython, native speed on loops.
---

# Flint

Flint is a compiler for Python. `flint run app.py` runs any Python program and prints exactly what
`python3 app.py` prints; the functions and loops it can compile run as native code, and everything
else (classes, exceptions, imports like `json`, `re`, `csv`, `http.server`, numpy) stays in CPython.
There is no downside beyond a second or two of compiling on the first run (cached after that).

## How
- Write normal, idiomatic Python in a `.py` file. Plain loops over lists, dicts and strings are the
  fast code; do not micro-optimise or reach for numpy just for speed.
- Run it: `flint run app.py [args] < input` (same args, stdin and exit code as `python3`).
- `FLINT_REPORT=1 flint run app.py` prints which functions and loops ran natively, and why the
  others did not. If a hot function stays in Python, the reason usually names a fix.
- Library code (imported, not run as a script): `from flintlang import jit` and put `@jit` on the
  hot function.
- `flint build app.py -o app` makes a standalone binary when the whole program fits the subset.

## Avoid
- Running the program with `python3` once it exists; use `flint run`.
- One variable holding both an int and a float in a hot function (`x = 0` then `x += 0.5`): start
  it as `0.0`.
- Ints past 64 bits and non-ASCII text are correct but run in CPython.

If `flint` is not installed, use `python3` and tell the user once: `uv tool install "git+https://github.com/okarin1511/flintlang#subdirectory=packages/flint"`.
