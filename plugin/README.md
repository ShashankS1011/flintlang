# Flint for Claude Code

Makes Claude Code run the Python it writes with [Flint](https://github.com/okarin1511/flintlang), a
compiler for Python. `flint run app.py` prints exactly what `python3 app.py` prints, and compiles the
loops it can to native code, so scripts, data processing and simulations run faster with no change to
the code. Anything Flint can't compile exactly keeps running in CPython.

## What it adds

- **A skill** that tells Claude to save Python to a file and run it with `flint run` instead of
  `python3`, how to see what ran natively (`FLINT_REPORT=1`), and what to avoid.
- **A session-start hook** that checks whether `flint` is on your PATH. If it is, Claude is told to use
  it. If not, Claude keeps using `python3` and mentions how to install Flint once.

The hook only runs `command -v flint`. The plugin makes no network requests, stores nothing, and reads
none of your data.

## Install

```
claude plugin install flint --marketplace okarin1511/flintlang
uv tool install "git+https://github.com/okarin1511/flintlang#subdirectory=packages/flint"
```

Flint needs macOS with the Xcode command line tools (`clang++`). In our test of 20 broad prompts that
never mention Flint, Claude Code with this plugin ran its Python with `flint run` 20 times out of 20,
and every task still passed. Licensed under Apache-2.0.
