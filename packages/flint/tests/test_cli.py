"""`flint run` on programs that fail or exit: same exit code and error as CPython, without Flint's own frames."""
import subprocess
import sys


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
