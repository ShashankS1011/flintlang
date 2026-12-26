"""`flint run` on programs that fail or exit: same exit code and error as CPython, without Flint's own frames."""
import os
import subprocess
import sys

import pytest


def run(args, tmp_path, src):
    p = tmp_path / "prog.py"
    p.write_text(src)
    return subprocess.run([sys.executable] + args + [str(p)], capture_output=True, text=True, timeout=120)


def test_uncaught_error_looks_like_python(tmp_path):
    src = "def f():\n    raise ValueError('boom')\n\nf()\n"
    want = run([], tmp_path, src)
    got = run(["-m", "flintlang", "run"], tmp_path, src)
    assert got.returncode == want.returncode == 1
    assert got.stderr == want.stderr
    assert "flintlang" not in got.stderr


def test_exit_code_passes_through(tmp_path):
    src = "import sys\ntry:\n    sys.exit(3)\nexcept KeyError:\n    pass\n"
    assert run(["-m", "flintlang", "run"], tmp_path, src).returncode == 3


def test_changing_size_while_looping_stops_like_python(tmp_path):
    # Native builds: the same output up to the error, then the same exception and exit code.
    for src in ["d = {1: 2, 3: 4}\nfor k in d:\n    print(k)\n    d[k * 10] = 0\n",
                "s = {1, 2, 3}\nfor x in s:\n    print(x)\n    if x == 3:\n        s.discard(x)\n"]:
        want = run([], tmp_path, src)
        got = run(["-m", "flintlang", "run"], tmp_path, src)
        assert got.returncode == want.returncode == 1
        assert got.stdout == want.stdout
        assert want.stderr.splitlines()[-1] == got.stderr.splitlines()[-1]


def test_restart_reuses_decisions_but_not_stale_constants(tmp_path):
    # Hybrid (a class keeps it from compiling whole); f() compiles with the global N inlined.
    src = ("import sys\n\nclass Box:\n    pass\n\nN = int(sys.argv[1])\n\n\ndef f(k):\n    t = 0\n"
           "    for i in range(k):\n        t += i % N\n    return t\n\n\nprint(f(1000), Box.__name__)\n")
    p = tmp_path / "prog.py"
    p.write_text(src)
    for arg in ["7", "7", "11", "7"]:
        want = subprocess.run([sys.executable, str(p), arg], capture_output=True, text=True)
        got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p), arg], capture_output=True, text=True,
                             env={**__import__("os").environ, "FLINT_REPORT": "1"})
        assert got.stdout == want.stdout
        assert "f(int) -> native" in got.stderr


def test_report_gives_the_real_reason_for_globals(tmp_path):
    src = ("TABLE = {'x': 1}\n\n\ndef shout(s):\n    return s.upper()\n\n\ndef look(k):\n    t = 0\n"
           "    for i in range(3):\n        t += TABLE[k]\n    return t\n\n\ndef apply_all(xs):\n    f = shout\n"
           "    return [f(x) for x in xs]\n\n\nprint(look('x'), apply_all(['p']))\n")
    (tmp_path / "prog.py").write_text(src)
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(tmp_path / "prog.py")], capture_output=True,
                         text=True, env={**__import__("os").environ, "FLINT_REPORT": "1"})
    assert got.stdout == "3 ['P']\n"
    assert "look(str) -> python: line 11: reads global TABLE (a dict" in got.stderr
    assert "apply_all(list[str]) -> python: line 16: shout is a function" in got.stderr
    assert "not defined" not in got.stderr


def test_native_overflow_reruns_in_python_or_stops_clearly(tmp_path):
    src = "import sys\nx = int(sys.stdin.read())\nprint('start')\nfor i in range(70):\n    x = x * 2\nprint(x)\n"
    p = tmp_path / "prog.py"
    p.write_text(src)
    want = subprocess.run([sys.executable, str(p)], input="3\n", capture_output=True, text=True)
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p)], input="3\n", capture_output=True, text=True)
    assert got.returncode == 0 and got.stdout == want.stdout
    # A standalone binary cannot rerun: it stops with an error rather than print a wrong number.
    subprocess.run([sys.executable, "-m", "flintlang", "build", str(p), "-o", str(tmp_path / "prog")], check=True)
    alone = subprocess.run([str(tmp_path / "prog")], input="3\n", capture_output=True, text=True)
    assert alone.returncode == 1 and alone.stdout == "start\n"
    assert alone.stderr.startswith("OverflowError: an int outgrew 64 bits")


BEYOND_64_BITS = ["n << 63", "-(-n - 1)", "abs(-n - 1)", "(-n - 1) // -1", "int(1e19 * n)", "math.factorial(20 + n)",
                  "math.comb(100, 50 * n)", "math.lcm(2 ** 62, 3 * n)", "int('9' * (19 + n))", "pow(2, -n)",
                  "(-8.0 * n) ** (1 / 3)", "n ** 64", "sum([n, 9223372036854775807])", "sum([0.5][:n - 1])",
                  "sum(x * 0.5 for x in range(n - 1))"]


@pytest.mark.parametrize("expr", BEYOND_64_BITS)
def test_results_past_64_bits_rerun_in_python(tmp_path, expr):
    src = f"import math, sys\nn = int(sys.argv[1])\nprint({expr})\n"
    p = tmp_path / "prog.py"
    p.write_text(src)
    subprocess.run([sys.executable, "-m", "flintlang", "build", str(p), "-o", str(tmp_path / "prog")], check=True)
    want = subprocess.run([sys.executable, str(p), "1"], capture_output=True, text=True)
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p), "1"], capture_output=True, text=True)
    assert (got.returncode, got.stdout) == (want.returncode, want.stdout) == (0, want.stdout)


PYTHON_ERRORS = ["1.0 // (n - 1.0)", "1.0 % (n - 1.0)", "1 % (n - 1)", "int('12a' * n)", "pow(2, 3, n - 1)", "1 << -n",
                 "math.factorial(-n)", "math.isqrt(-n)", "float('1.5x' * n)", "int(float('nan') * n)",
                 "list(range(1, 5, n - 1))", "0.0 ** -n", "10.0 ** (400 * n)", "int('9' * n, 37)", "int('010' * n, 0)",
                 "max(list(range(n - 1)))", "min([n * 0.5 for _ in range(n - 1)])", "max(x for x in range(n - 1))",
                 "min(list(range(n - 1)), key=lambda v: -v)", "{'a': n}['b' * n]", "{7: n}[n + 5]",
                 "{(1, 2): n}[(n, 3)]", "{'k': n}.pop('q' * n)", "f'{n:.2}'", "f'{n:^12.4x}'", "f'{n * 2.5:d}'",
                 "f'{str(n):d}'", "f'{n == 1:.2}'"]


@pytest.mark.parametrize("expr", PYTHON_ERRORS)
def test_errors_match_python(tmp_path, expr):
    src = f"import math, sys\nn = int(sys.argv[1])\nprint('before')\nprint({expr})\n"
    p = tmp_path / "prog.py"
    p.write_text(src)
    subprocess.run([sys.executable, "-m", "flintlang", "build", str(p), "-o", str(tmp_path / "prog")], check=True)
    want = subprocess.run([sys.executable, str(p), "1"], capture_output=True, text=True)
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p), "1"], capture_output=True, text=True)
    assert got.returncode == want.returncode == 1
    assert got.stdout == want.stdout
    assert got.stderr.splitlines()[-1] == want.stderr.splitlines()[-1]


@pytest.mark.parametrize("expr", ["math.sqrt(-n)", "math.log(0 * n)", "math.log(-n)", "math.exp(1000 * n)",
                                  "math.log(5, n)", "math.tan(float('inf') * n)", "math.pow(0, -n)",
                                  "math.pow(10, 400 * n)", "math.acos(2 * n)"])
def test_math_errors_match_python(tmp_path, expr):
    test_errors_match_python(tmp_path, expr)


@pytest.mark.parametrize("src", [
    "n = 2\nfor i in range(n):\n    print(i)\nprint(after)\nafter = 1\n",
    "x = 0\nif x > 1:\n    y = 2\nprint(x)\ny += 1\n",
    "def f(k):\n    if k > 1:\n        r = k\n    return r\n\n\nprint(f(5))\nprint(f(0))\n",
    "def g():\n    return M * 2\n\n\nprint(g())\nM = 1\n",
    "total = 0\nfor i in range(3):\n    if i == 2:\n        print(prevv)\n    total += i\nprevv = 1\n",
])
def test_unbound_reads_fail_like_python(tmp_path, src):
    # Native code reads a variable before any assignment reached it: python3's NameError or
    # UnboundLocalError, after the same output, never a stale zero.
    p = tmp_path / "prog.py"
    p.write_text(src)
    subprocess.run([sys.executable, "-m", "flintlang", "build", str(p), "-o", str(tmp_path / "prog")], check=True)
    want = subprocess.run([sys.executable, str(p)], capture_output=True, text=True)
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p)], capture_output=True, text=True)
    assert (got.returncode, got.stdout) == (want.returncode, want.stdout) and want.returncode == 1
    assert got.stderr.splitlines()[-1] == want.stderr.splitlines()[-1]
    # A standalone binary cannot rerun in CPython: it raises the same error itself (without the
    # "Did you mean" suggestion CPython 3.12+ adds).
    alone = subprocess.run([str(tmp_path / "prog")], capture_output=True, text=True)
    assert (alone.returncode, alone.stdout) == (1, want.stdout)
    assert alone.stderr.splitlines()[-1] == want.stderr.splitlines()[-1].split(". Did you mean")[0]


@pytest.mark.parametrize("src", [
    "for w in []:\n    print(len(w))\nprint(sorted([], key=len), [len(w) for w in []])\n",
    "xs = [5, 6]\nif len(xs) > 10:\n    print('' in never_set)\nprint(xs)\n",
    "xs = [5, 6, 7]\ni = 1\ni += 0.5\nif len(xs) > 10:\n    del xs[i]\ndel xs[1]\nprint(xs, i)\n",
])
def test_code_only_python_can_type_falls_back_cleanly(tmp_path, src):
    # Constructs native code cannot type (they could only fail in Python) keep the program in CPython,
    # with Python's output and no internal-error note from the C++ backend.
    want = run([], tmp_path, src)
    got = run(["-m", "flintlang", "run"], tmp_path, src)
    assert (got.returncode, got.stdout) == (want.returncode, want.stdout) == (0, want.stdout)
    assert "internal error" not in got.stderr


def test_loops_of_functions_that_stay_in_python_are_outlined(tmp_path):
    prog = os.path.join(os.path.dirname(__file__), "programs", "outline_loops.py")
    data = open(prog[:-3] + ".in").read()
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", prog], input=data, capture_output=True, text=True,
                         env={**os.environ, "FLINT_REPORT": "1"})
    report = got.stderr
    assert "main: loop at line 16 (int, int, int, int) -> native" in report
    assert "main: loop at line 26 (int, int) -> native" in report
    assert "main: loop at line 30 (int) -> native, but a call fell back to python (an int outgrew 64 bits)" in report
    assert "main: loop at line 33 (list[int]) -> python: __flint_main_L33() changes a container it was given" in report
    assert "loop at line 37" not in report


def test_backend_failure_runs_in_python(tmp_path):
    # If clang rejects the generated C++ (a Flint bug), `flint run` still prints what python3 prints.
    cxx = tmp_path / "cxx"
    cxx.write_text('#!/bin/sh\ncase "$*" in *c++-header*) exec clang++ "$@";; esac\necho "rejected" >&2\nexit 1\n')
    cxx.chmod(0o755)
    src = "total = 0\nfor i in range(10):\n    total += i\nprint(total)\n"
    want = run([], tmp_path, src)
    p = tmp_path / "prog.py"
    env = {**os.environ, "FLINT_CXX": str(cxx), "FLINT_CACHE": str(tmp_path / "cache")}
    got = subprocess.run([sys.executable, "-m", "flintlang", "run", str(p)], capture_output=True, text=True, env=env)
    assert got.returncode == 0 and got.stdout == want.stdout == "45\n"
    assert "internal error" in got.stderr
    b = subprocess.run([sys.executable, "-m", "flintlang", "build", str(p), "-o", str(tmp_path / "x")],
                       capture_output=True, text=True, env=env)
    assert b.returncode == 2 and "rejected" in b.stderr


def test_unrunnable_paths_fail_like_python(tmp_path):
    # A missing file, a directory, a binary file, an unreadable file: python3's own message and exit code.
    (tmp_path / "adir").mkdir()
    (tmp_path / "bin.py").write_bytes(b"\x00\x01\xff\xfe")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__main__.py").write_text("print('run as a directory')\n")
    paths = ["nope.py", "adir", "bin.py", "pkg"]
    if os.geteuid() != 0:  # root can read anything
        (tmp_path / "locked.py").write_text("print(1)\n")
        (tmp_path / "locked.py").chmod(0)
        paths.append("locked.py")
    for name in paths:
        p = str(tmp_path / name)
        want = subprocess.run([sys.executable, p], capture_output=True, text=True)
        got = subprocess.run([sys.executable, "-m", "flintlang", "run", p], capture_output=True, text=True)
        assert (got.returncode, got.stdout, got.stderr) == (want.returncode, want.stdout, want.stderr), name
