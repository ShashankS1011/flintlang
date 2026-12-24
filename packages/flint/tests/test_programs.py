"""Every program in tests/programs/ must print the same thing under `flint run` as under CPython.

A first line `# args: ...` gives its command-line arguments. A program that compiles as a whole runs natively; anything else runs in hybrid mode. Both must agree with Python.
"""
import glob
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = sorted(glob.glob(os.path.join(HERE, "programs", "*.py")))


@pytest.mark.parametrize("path", PROGRAMS, ids=[os.path.basename(p)[:-3] for p in PROGRAMS])
def test_matches_cpython(path):
    with open(path) as f:
        first = f.readline()
    args = first.split(":", 1)[1].split() if first.startswith("# args:") else []
    want = subprocess.run([sys.executable, path] + args, capture_output=True, text=True, timeout=120)
    assert want.returncode == 0, want.stderr
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", path] + args, capture_output=True, text=True, timeout=300)
    assert got.returncode == 0, got.stderr
    assert got.stdout == want.stdout
