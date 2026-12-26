# Governance

These rules are binding for every change to this repository, from anyone. They are short on purpose.

## The rule

**Every observable difference from CPython is a bug.** If `flint run app.py` and `python3 app.py`
print different things, exit with different codes, or raise different errors, Flint is wrong, however
small the difference. A faster answer that differs from Python's is not acceptable, and neither is an
answer that is only approximately equal: when Flint cannot do something exactly, it must run that code
in CPython instead. The same holds for nx-flint against NetworkX: results must be `==`, not close.

Every decision below is made against this rule first and speed second.

## Who decides

Flint is maintained by Aseem Khandekar ([@okarin1511](https://github.com/okarin1511)), who has final
say on what is merged, on the roadmap, and on how these rules are read. `.github/CODEOWNERS` makes
the maintainer's review required on every pull request.

## How decisions are made

- **Small changes** (a bug fix, a missing method, a new test, docs) are decided in the pull request.
- **Anything larger** (a new feature, a change to how hybrid mode or the native subset works, a new
  nx-flint algorithm, a new dependency, a new platform) starts as an issue. The maintainer agrees the
  approach there before code is written, so nobody spends a week on something that cannot be merged.
- **Disagreements** are settled in the issue with evidence: a program whose output differs from
  `python3`, or before/after numbers. If it is still open, the maintainer decides and says why.

## Claim an issue before you work on it

To avoid two people building the same thing (as happened with
[#10](https://github.com/okarin1511/flintlang/pull/10), loop outlining built in parallel with the version
that landed on `main`, and closed for that reason):

1. Comment on the issue that you want to take it, with a sentence on how you plan to do it.
2. Wait for the maintainer to **assign** it to you. Only then start; the `claimed` label marks it.
3. If there is no visible progress (a draft PR or an update) for 14 days, the issue may be unassigned
   so someone else can take it. Just comment if you need more time.

A pull request for an issue that is assigned to someone else, or that was never discussed when the
issue needed discussion, may be closed without review.

## What every pull request must meet

- **One change per pull request.** A fix and a refactor are two pull requests. Nothing unrelated:
  no drive-by reformatting, renames or dependency bumps.
- **Linked to an issue** (`Fixes #N`), except for trivial fixes such as a typo.
- **Tests.** A bug fix or language feature adds a program under `packages/flint/tests/programs/` that
  prints the same under `flint run` as under `python3`; an nx-flint change extends its tests (see
  [CONTRIBUTING.md](CONTRIBUTING.md)). `make test` passes locally and in CI.
- **Performance changes carry numbers.** Anything that claims to be faster, or that could be slower,
  states before/after timings in the description: the program, the input, the machine, and best of N.
- **Correctness first.** A change that makes any test program differ from CPython is not merged,
  whatever it gains in speed.

## How changes reach `main`

`main` is protected. Pull requests need the CI checks to pass on an up-to-date branch, an approving
review from the code owner, and every review conversation resolved; history is linear (squash or
rebase merges), and force pushes and branch deletion are blocked. The maintainer, as repository
admin, can push directly to `main` and is held to the same rules above in what he pushes.

## Conduct and security

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md). Vulnerabilities are reported
privately as described in [SECURITY.md](SECURITY.md), never in a public issue.

## Changing these rules

Changes to this file go through a pull request like any other change, and need the maintainer's approval.
