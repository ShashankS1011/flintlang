"""Every program in tests/programs/ must print the same thing under `flint run` as under CPython.

A first line `# args: ...` gives its command-line arguments, and a file next to it with the same name
ending in `.in` is fed to it on stdin. Programs run in a fresh temporary directory, so they may write files. A program that compiles as a whole runs natively; anything else runs in hybrid mode. Both must agree with Python.
A line `# flint: native` in the leading comments also requires the program to compile as a whole, so a
test of the native compiler cannot pass by quietly running in hybrid mode.
"""
import glob
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = sorted(glob.glob(os.path.join(HERE, "programs", "*.py")))


def header(path):
    lines = []
    with open(path) as f:
        for line in f:
            if not line.startswith("#"):
                break
            lines.append(line.strip())
    return lines


@pytest.mark.parametrize("path", PROGRAMS, ids=[os.path.basename(p)[:-3] for p in PROGRAMS])
def test_matches_cpython(path, tmp_path):
    head = header(path)
    args = head[0].split(":", 1)[1].split() if head and head[0].startswith("# args:") else []
    stdin = path[:-3] + ".in"
    data = open(stdin).read() if os.path.exists(stdin) else ""
    if "# flint: native" in head:
        b = subprocess.run([sys.executable, "-m", "flintlang", "build", path, "-o", str(tmp_path / "prog")],
                           capture_output=True, text=True, timeout=300)
        assert b.returncode == 0, "must compile as a whole program:\n" + b.stderr
    want = subprocess.run([sys.executable, path] + args, input=data, capture_output=True, text=True, timeout=120,
                          cwd=tmp_path)
    assert want.returncode == 0, want.stderr
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", path] + args, input=data, capture_output=True,
                         text=True, timeout=300, cwd=tmp_path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == want.stdout
