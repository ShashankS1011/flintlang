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
                 "list(range(1, 5, n - 1))", "0.0 ** -n", "10.0 ** (400 * n)", "int('9' * n, 37)", "int('010' * n, 0)"]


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


def run_reported(path):
    return subprocess.run([sys.executable, "-m", "flintlang", "run", str(path)], capture_output=True,
                          text=True, timeout=300, env={**os.environ, "FLINT_REPORT": "1"})


def test_hot_loop_outlined_when_main_cannot_compile_whole(tmp_path):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs", "hybrid_loop_outline.py")
    want = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=120)
    got = run_reported(path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == want.stdout
    assert "main loop at line 9(int, int) -> native (outlined loop)" in got.stderr


def test_loop_mutating_python_list_stays_python(tmp_path):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "programs", "hybrid_loop_unsafe.py")
    want = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=120)
    got = run_reported(path)
    assert got.returncode == 0, got.stderr
    assert got.stdout == want.stdout == "1001 999 499500\n"
    assert "main loop at line 9(int, list[int]) -> python: loop changes a container it was given" in got.stderr


def test_outlined_loop_overflow_falls_back_exactly(tmp_path):
    src = ("def main():\n    x = 1\n    try:\n        n = 70\n    except ValueError:\n        n = 0\n"
           "    for i in range(n):\n        x = x * 2\n    print(x)\n\n\nmain()\n")
    p = tmp_path / "prog.py"
    p.write_text(src)
    got = run_reported(p)
    assert got.returncode == 0, got.stderr
    assert got.stdout == f"{2 ** 70}\n"
    assert "main loop at line 7(int, int) -> native, but a call fell back to python" in got.stderr
    assert "an int outgrew 64 bits" in got.stderr


def test_loop_returning_from_function_is_not_outlined(tmp_path):
    src = ("def main():\n    try:\n        n = 10\n    except ValueError:\n        n = 0\n"
           "    for i in range(n):\n        if i == 3:\n            return i\n    return -1\n\n\nprint(main())\n")
    p = tmp_path / "prog.py"
    p.write_text(src)
    got = run_reported(p)
    assert got.returncode == 0, got.stderr
    assert got.stdout == "3\n"
    assert "main loop at line 6() -> python: loop returns from the function (loop not outlined)" in got.stderr
