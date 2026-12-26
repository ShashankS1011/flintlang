# Security policy

## Reporting a vulnerability

Please report security problems **privately**, through GitHub:

1. Open the repository's [Security tab](https://github.com/okarin1511/flintlang/security).
2. Click **Report a vulnerability** and describe the problem.

Only the maintainer sees the report. Please do not open a public issue, pull request or discussion
for a vulnerability.

A useful report has the Flint version (or commit), your OS and Python version, a minimal program or
command that shows the problem, and what an attacker gains.

You can expect an acknowledgement within a week. Once a fix is ready we publish a GitHub security
advisory and credit you, unless you ask us not to.

## What counts

Flint compiles Python to C++ and runs the result, and it caches compiled code in `~/.cache/flint`
(or `FLINT_CACHE`). Examples of what we treat as vulnerabilities:

- generated native code that reads or writes memory out of bounds where CPython would raise
  (for example a missing bounds check on an index);
- a way for one user's input or source file to make Flint load or run a cached binary built from
  different code;
- the release workflow or packages publishing something other than what is in this repository.

A program that prints something different from `python3` is a correctness bug, not a security
issue (unless it is one of the above): please file it as a normal
[bug report](https://github.com/okarin1511/flintlang/issues/new?template=bug_report.yml).

## Supported versions

Flint is at v0.1 and has not been released to PyPI yet. Fixes go to `main` and into the next release.
