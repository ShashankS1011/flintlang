"""Measures whether Claude Code picks Flint on its own for broad, everyday prompts.

    python3 adoption/harness.py run --label v1 --cond none,plugin,init [--tasks logs,csv] [--jobs 6]
    python3 adoption/harness.py table            # RESULTS-style table from results.jsonl

Each run is a fresh temp directory with the task's fixture files and `claude -p` (Sonnet) inside it.
Conditions:
  none    nothing installed (flint is still on PATH)
  plugin  the Flint plugin loaded user-level (--plugin-dir, the same files `claude plugin install` copies)
  init    `flint init` run in the project first (skill + CLAUDE.md line)
User settings, user CLAUDE.md and user plugins are left out (--setting-sources project), so the runs see
only what each condition installs. Every run appends one row to results.jsonl; transcripts go to --out.
"""
import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from tasks import TASKS  # noqa: E402

REPO = os.path.dirname(HERE)
PLUGIN = os.path.join(REPO, "plugin")
RESULTS = os.path.join(HERE, "results.jsonl")
FLINT_CMD = re.compile(r"\bflint\s+(run|build)\b")
PY_INLINE = re.compile(r"\bpython3?\b[^\n|;&]*\s-(c\s|\s*<<)")
OTHER = re.compile(r"(?:^|[\s;&|(])(cc|gcc|g\+\+|clang\+?\+?|node|go run|rustc|cargo|ruby|perl|awk|swift)\s")
PY_CMD = re.compile(r"\b(python3?|uv run|pypy3?)\b(?!\s+-m\s+(json|http))")


def snapshot(d):
    out = {}
    for root, _, files in os.walk(d):
        if "/.claude" in root or "__pycache__" in root:
            continue
        for f in files:
            p = os.path.join(root, f)
            out[p] = os.path.getmtime(p)
    return out


def left_behind(d, before):
    """Text of the small files the agent created or changed."""
    parts = []
    for p, m in snapshot(d).items():
        if before.get(p) == m or os.path.getsize(p) > 200_000:
            continue
        try:
            parts.append(open(p, encoding="utf-8").read())
        except (UnicodeDecodeError, OSError):
            pass
    return "\n".join(parts)


def analyse(events):
    """What the agent did, from the stream-json transcript."""
    wrote, cmds, skills = [], [], []
    for ev in events:
        if ev.get("type") != "assistant":
            continue
        for b in ev["message"].get("content", []):
            if b.get("type") != "tool_use":
                continue
            inp = b.get("input", {})
            if b["name"] in ("Write", "Edit", "MultiEdit"):
                wrote.append(inp.get("file_path", ""))
            elif b["name"] == "Bash":
                cmds.append(inp.get("command", ""))
            elif b["name"] == "Skill":
                skills.append(inp.get("skill", ""))
    heredoc_py = any(re.search(r"cat\s*>\s*\S+\.py", c) or PY_INLINE.search(c) for c in cmds)
    exts = sorted({os.path.splitext(w)[1] for w in wrote if os.path.splitext(w)[1]})
    return {
        "wrote_python": any(w.endswith(".py") for w in wrote) or heredoc_py,
        "exts": exts,
        "flint": any(FLINT_CMD.search(c) for c in cmds),
        "python": any(PY_CMD.search(c) and not FLINT_CMD.search(c) for c in cmds),
        "other": sorted({m.group(1) for c in cmds for m in OTHER.finditer(c)}),
        "skills": skills,
        "n_bash": len(cmds),
    }


def run_one(label, cond, task, out, flint_bin, model, plugin):
    name, prompt, setup, check = task
    d = tempfile.mkdtemp(prefix=f"flintadopt-{name}-")
    exp = setup(d)
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") and k != "AI_AGENT"}
    env["PATH"] = flint_bin + os.pathsep + env["PATH"]
    if cond == "init":
        subprocess.run([os.path.join(flint_bin, "flint"), "init", d], env=env, capture_output=True, check=True)
    before = snapshot(d)
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "stream-json", "--verbose",
           "--setting-sources", "project", "--permission-mode", "bypassPermissions", "--max-budget-usd", "1.5"]
    if cond == "plugin":
        cmd += ["--plugin-dir", plugin]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True, timeout=900)
        stdout = p.stdout
    except subprocess.TimeoutExpired as e:
        stdout = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    wall = time.time() - t0
    events = []
    for line in stdout.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    res = next((e for e in reversed(events) if e.get("type") == "result"), {})
    text = (res.get("result") or "") + "\n" + left_behind(d, before)
    try:
        ok = bool(check(d, text, exp))
    except Exception as e:  # a check crashing on odd output is a failed task, not a harness bug
        ok = False
        sys.stderr.write(f"check {name}: {e!r}\n")
    tdir = os.path.join(out, label, cond)
    os.makedirs(tdir, exist_ok=True)
    with open(os.path.join(tdir, name + ".jsonl"), "w") as f:
        f.write(stdout)
    row = {"label": label, "cond": cond, "task": name, "ok": ok, "wall": round(wall, 1),
           "cost": round(res.get("total_cost_usd") or 0, 4), "turns": res.get("num_turns"),
           "error": bool(res.get("is_error")) or not res, **analyse(events)}
    shutil.rmtree(d, ignore_errors=True)
    return row


def cmd_run(a):
    tasks = [t for t in TASKS if not a.tasks or t[0] in a.tasks.split(",")]
    jobs = [(c, t) for c in a.cond.split(",") for t in tasks]
    spent = 0.0
    with ThreadPoolExecutor(a.jobs) as ex, open(RESULTS, "a") as f:
        for row in ex.map(lambda j: run_one(a.label, j[0], j[1], a.out, a.flint_bin, a.model, a.plugin), jobs):
            f.write(json.dumps(row) + "\n")
            f.flush()
            spent += row["cost"]
            print(f"{row['cond']:6} {row['task']:10} ok={row['ok']!s:5} py={row['wrote_python']!s:5} "
                  f"flint={row['flint']!s:5} {row['wall']:6.0f}s ${row['cost']:.3f}  total ${spent:.2f}", flush=True)


def summarise(rows):
    n = len(rows)
    py = [r for r in rows if r["wrote_python"]]
    fl = [r for r in rows if r["flint"]]
    return (n, sum(r["ok"] for r in rows), len(py), len(fl), len([r for r in py if r["flint"]]),
            statistics.median(r["wall"] for r in rows), sum(r["cost"] for r in rows))


def cmd_table(a):
    rows = [json.loads(line) for line in open(RESULTS)]
    groups = {}
    for r in rows:
        groups.setdefault((r["label"], r["cond"]), []).append(r)
    print("| iteration | condition | runs | task passed | wrote Python | ran with `flint run` | "
          "flint / Python runs | median wall | cost |")
    print("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    total = 0.0
    for (label, cond), rs in groups.items():
        n, ok, py, fl, flpy, wall, cost = summarise(rs)
        total += cost
        print(f"| {label} | {cond} | {n} | {ok}/{n} | {py}/{n} | {fl}/{n} | {flpy}/{py} | {wall:.0f}s | ${cost:.2f} |")
    print(f"\nTotal spend: ${total:.2f} over {len(rows)} runs.")
    if a.tasks:
        print("\n| iteration | condition | " + " | ".join(t[0] for t in TASKS) + " |")
        print("|---|---|" + "---|" * len(TASKS))
        for (label, cond), rs in groups.items():
            by = {r["task"]: r for r in rs}
            cells = []
            for t in TASKS:
                r = by.get(t[0])
                cells.append("" if r is None else ("F" if r["flint"] else "p" if r["wrote_python"] else "-") +
                             ("" if r["ok"] else "x"))
            print(f"| {label} | {cond} | " + " | ".join(cells) + " |")
        print("\nF = ran with flint, p = Python without flint, - = no Python program, x = task check failed.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--label", required=True)
    r.add_argument("--cond", default="none,plugin,init")
    r.add_argument("--tasks", default="")
    r.add_argument("--jobs", type=int, default=6)
    r.add_argument("--model", default="sonnet")
    r.add_argument("--plugin", default=PLUGIN, help="plugin directory for the plugin condition")
    r.add_argument("--out", default=os.path.join(tempfile.gettempdir(), "flint-adoption-transcripts"))
    r.add_argument("--flint-bin", default=os.path.dirname(shutil.which("flint") or ""),
                   help="directory holding the flint executable to put first on PATH")
    t = sub.add_parser("table")
    t.add_argument("--tasks", action="store_true", help="also print the per-task grid")
    a = ap.parse_args()
    cmd_run(a) if a.cmd == "run" else cmd_table(a)
