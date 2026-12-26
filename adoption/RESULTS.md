# Does Claude Code pick Flint on its own?

Twenty broad, everyday prompts (a log analyzer, a photo de-duplicator, CSV and JSONL summaries, a tiny
HTTP service, an expense-tracker CLI, a maze, sudoku, Game of Life, a backtest, ...), none of which
mention Flint, Python or speed. Each run is `claude -p` with Sonnet in a fresh temp directory holding
that task's seeded fixture files, with `flint` on PATH. The prompts, fixtures and answer checks are in
[tasks.py](tasks.py), the runner in [harness.py](harness.py), and every run's row in
[results.jsonl](results.jsonl).

Conditions:

- **none**: nothing installed.
- **plugin**: the Flint plugin, loaded the way a user-level install loads it.
- **init**: `flint init` run in the project (a skill and a CLAUDE.md line).

User settings, user CLAUDE.md and user plugins are excluded (`--setting-sources project`), so each run
sees only what its condition installs.

## Results (Claude Code 2.1.311, Sonnet, 26 Dec 2026)

| iteration | condition | runs | task passed | wrote Python | ran with `flint run` | flint / Python runs | median wall | cost |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | none | 20 | 20/20 | 18/20 | 0/20 | 0/18 | 11s | $1.16 |
| v1 | plugin (skill only) | 20 | 20/20 | 19/20 | 17/20 | 17/19 | 11s | $1.26 |
| v1 | init | 20 | 20/20 | 20/20 | 20/20 | 20/20 | 12s | $1.40 |
| v2 | plugin (sharper skill description) | 20 | 20/20 | 20/20 | 20/20 | 20/20 | 15s | $1.27 |
| v2-repeat | plugin (same as v2) | 20 | 20/20 | 17/20 | 17/20 | 17/17 | 11s | $1.28 |
| v2-flint-missing | plugin, `flint` not on PATH | 6 | 6/6 | 6/6 | 5/6 tried | n/a | 15s | $0.43 |
| v3-hook | plugin (v2 skill + SessionStart hook) | 20 | 20/20 | 20/20 | 20/20 | 20/20 | 12s | $1.29 |
| v3-hook-repeat | plugin (same as v3) | 20 | 20/20 | 20/20 | 20/20 | 20/20 | 31s | $1.15 |
| github-install | plugin installed from GitHub | 6 | 6/6 | 6/6 | 6/6 | 6/6 | 142s | $0.37 |

Total: $9.61 over 152 runs, plus $0.34 for a 6-run pilot of the harness.

Per task (F = ran with `flint run`, p = Python without flint, - = no Python program):

| iteration | condition | logs | photos | csv | monty | primes | collatz | words | http | maze | events | links | life | coins | contacts | expenses | sudoku | anagrams | deps | reconcile | backtest |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 | none | p | p | p | p | - | - | p | p | p | p | p | p | p | p | p | p | p | p | p | p |
| v1 | plugin | F | F | F | F | F | F | F | F | F | F | - | F | p | F | F | F | F | F | p | F |
| v1 | init | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F |
| v2 | plugin | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F |
| v2-repeat | plugin | F | F | F | F | F | F | F | F | F | F | - | F | F | F | F | F | - | - | F | F |
| v3-hook | plugin | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F |
| v3-hook-repeat | plugin | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F | F |

## What the iterations showed

- **Nothing installed: never.** With `flint` on PATH but no guidance, Sonnet ran 0 of 20 with
  Flint. It wrote Python 18 times and C twice (primes, collatz).
- **v1, skill only (17/20).** The misses were runs where the skill never loaded: a bash/grep link
  checker, and two quick `python3` scripts (coins, reconcile).
- **v2, a description that says "before running any Python you write, even a one-off" (20/20,
  then 17/20 on the repeat).** Every Python program ran with Flint in both runs. The three repeat
  misses used awk, perl or plain file reads, with no Python at all. That is the model choosing a
  different tool, not ignoring the skill.
- **v3, adding a one-line SessionStart hook (20/20 twice).** The hook prints whether `flint` is on
  PATH. When it is, it adds "run any Python program you write with `flint run`". That closed the
  last gap, because the model now writes a Python script where it would otherwise have reached for
  awk or perl. Task success did not change.
- **Flint missing.** The skill tells the model to fall back to `python3` and to tell the user the
  install command once. It did both, and all 6 tasks still passed.
- **Cost of using Flint.** Within a batch, median wall time and cost track the none condition
  (11s vs 11s in v1). Wall times swing between batches with API latency and machine load: the
  github-install batch ran alongside `make test`.

## Caveats

- The answer checks are coarse: each looks for the expected value or file. Every condition passed
  every task, so this harness measures whether the model picks Flint. It cannot tell whether Flint
  made the answers better or worse.
- Runs execute in parallel, and the model often writes scratch files to fixed paths under `/tmp`
  (`/tmp/s/solve.py`). In four runs, another run had left a compiled binary at `/tmp/s`, so the
  script could not be written there. Flint then reported "internal error compiling /tmp/s/solve.py".
  The model rewrote the script elsewhere and the task passed. This shows a real Flint UX bug: a
  missing or unreadable script is reported as an internal compiler error with a traceback.
- One model (Sonnet), one Claude Code version, 20 prompts. The repeats show about +-3 runs of noise
  per batch for the skill-only plugin.

## Reproduce

```bash
python3 adoption/harness.py run --label mine --cond none,plugin,init --flint-bin "$(dirname "$(which flint)")"
python3 adoption/harness.py table --tasks
```
