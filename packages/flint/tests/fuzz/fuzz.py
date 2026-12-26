"""Differential fuzzer: random programs in Flint's typed subset, run under `flint run` and python3.

Each program is a list of top-level statements over typed variables (ints, floats, numbers that are
sometimes one and sometimes the other, bools, strs, lists, dicts, sets, tuples), using arithmetic,
string methods and formatting, slicing, comprehensions, sorting and the builtins Flint compiles. Both
runs must give the same stdout, the same exit code and the same last line on stderr. A program that
differs is minimized (statements removed while it still differs) and saved under found/.

  python fuzz.py [--seconds 600] [--count N] [--seed S] [--jobs J] [--keep]

Python's own output is the reference; nothing here is judged by eye.
"""
import argparse
import concurrent.futures as cf
import os
import random
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FOUND = os.path.join(HERE, "found")

WORDS = ["a", "b", "ab", "abc", "hello", "World", "x1", "  pad ", "a,b,c", "Mixed Case", "", "42", "-7", "3.5",
         "tab\there", "dot.dot", "zz", "Aa", "bB", "e e e"]
FLOAT_STRS = ['"1.5"', '"-2"', '"1e3"', '" 4.25 "']
FILLS = ['', ', "*"', ', "."']
JOINERS = ['", "', '""', '"-"']
PCT_INT = ['"%d"', '"%5d"', '"%-4d|"', '"%03d"', '"%x"']
PCT_FLOAT = ['"%.2f"', '"%8.3f"', '"%e"', '"%g"', '"%s"', '"%r"', '"%d"']
PCT_STR = ['"%s"', '"%5s|"', '"%-6s|"', '"%r"', '"%.2s"']
PCT_TWO = ['"%s and %s"', '"%d/%s"']
FORMATS = ['"{} {}"', '"{0}-{1}-{0}"', '"{:>5}|{:<4}"']
SPLITS = ['', '","', '" "', '"a"']
PARTS = ['","', '" "', '"b"']
FLOATS = ["0.1", "0.5", "2.5", "-1.25", "3.0", "1e10", "1e-05", "123.456", "-0.0", "0.0", "7.75", "2.675", "1.5"]


class Gen:
    """Builds one program. Variables are tracked by type; `num` ones may hold an int or a float."""

    def __init__(self, rnd):
        self.r = rnd
        self.vars = {}     # name -> type
        self.n = 0
        self.depth = 0

    # ----- helpers

    def pick(self, xs):
        return self.r.choice(xs)

    def chance(self, p):
        return self.r.random() < p

    def var(self, t):
        vs = [v for v, vt in self.vars.items() if vt == t]
        return self.pick(vs) if vs else None

    def fresh(self, t):
        self.n += 1
        name = f"{t.split('_')[0][:1]}{self.n}"
        self.vars[name] = t
        return name

    def small(self):
        return str(self.r.choice([0, 1, 2, 3, 5, 7, 10, -1, -3, 100, 12345, -42, 6, 9]))

    # ----- expressions by type

    def e(self, t, d=0):
        f = getattr(self, "e_" + t)
        if d > 2:
            v = self.var(t)
            return v if v and self.chance(0.7) else f(3)
        return f(d)

    def e_int(self, d):
        v = self.var("int")
        opts = [lambda: self.small()]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            a = lambda: self.e("int", d + 1)  # noqa: E731
            opts += [
                lambda: f"({a()} {self.pick(['+', '-', '*'])} {a()})",
                lambda: f"({a()} {self.pick(['//', '%'])} ({a()} % 7 + 1))",
                lambda: f"({a()} {self.pick(['//', '%'])} -({a()} % 5 + 1))",
                lambda: f"abs({a()})",
                lambda: f"{self.pick(['min', 'max'])}({a()}, {a()})",
                lambda: f"len({self.e('str', d + 1)})",
                lambda: f"len({self.e('list_int', d + 1)})",
                lambda: f"sum({self.e('list_int', d + 1)})",
                lambda: f"int({self.e('float', d + 1)} % 1000)",
                lambda: f"round({self.e('float', d + 1)} % 1000)",
                lambda: f"{self.e('str', d + 1)}.count({self.e('str', 3)!s})",
                lambda: f"{self.e('str', d + 1)}.find({self.e('str', 3)})",
                lambda: f"((({a()}) & 255) << {self.r.randint(0, 5)})",
                lambda: f"(({a()} ^ {a()}) | {self.r.randint(0, 9)})",
                lambda: f"(({a()} % 9) ** {self.r.randint(0, 4)})",
                lambda: f"divmod({a()}, {a()} % 4 + 1)[{self.r.randint(0, 1)}]",
                lambda: f"({a()} if {self.e('bool', d + 1)} else {a()})",
                lambda: f"(True + {a()})",
                lambda: f"sum(1 for c in {self.e('str', d + 1)} if c in 'aeiou')",
                lambda: f"int(str({a()}))",
                lambda: f"ord(({self.e('str', d + 1)} + 'q')[0])",
                lambda: f"-{a()}",
                lambda: f"max({self.e('list_int', d + 1)} + [0])",
            ]
        return self.pick(opts)()

    def e_float(self, d):
        v = self.var("float")
        opts = [lambda: self.pick(FLOATS)]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            a = lambda: self.e("float", d + 1)  # noqa: E731
            i = lambda: self.e("int", d + 1)  # noqa: E731
            opts += [
                lambda: f"({a()} {self.pick(['+', '-', '*'])} {self.pick([a, i])()})",
                lambda: f"({a()} / (abs({a()}) + 1))",
                lambda: f"({i()} / ({i()} % 7 + 1))",
                lambda: f"({a()} {self.pick(['//', '%'])} ({i()} % 3 + 1.5))",
                lambda: f"float({i()})",
                lambda: f"abs({a()})",
                lambda: f"round({a()}, {self.r.randint(0, 3)})",
                lambda: f"{self.pick(['min', 'max'])}({a()}, {a()})",
                lambda: f"sum({self.e('list_float', d + 1)})",
                lambda: f"math.sqrt(abs({a()}))",
                lambda: f"(math.floor({a()}) + 0.5)",
                lambda: f"float({self.pick(FLOAT_STRS)})",
                lambda: f"({a()} if {self.e('bool', d + 1)} else {a()})",
                lambda: f"-{a()}",
                lambda: f"((abs({a()}) % 10) ** 0.5)",
            ]
        return self.pick(opts)()

    def e_num(self, d):
        v = self.var("num")
        opts = [lambda: self.e("int", d + 1), lambda: self.e("float", d + 1)]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            a = lambda: self.e("num", d + 1)  # noqa: E731
            opts += [
                lambda: f"({a()} {self.pick(['+', '-', '*'])} {a()})",
                lambda: f"({a()} {self.pick(['//', '%'])} ({self.e('int', d + 1)} % 5 + 1))",
                lambda: f"({a()} / ({self.e('int', d + 1)} % 5 + 1))",
                lambda: f"{self.pick(['min', 'max'])}({a()}, {a()})",
                lambda: f"({self.e('int', d + 1)} if {self.e('bool', d + 1)} else {self.e('float', d + 1)})",
                lambda: f"abs({a()})",
                lambda: f"sum({self.e('list_num', d + 1)})",
                lambda: f"max({self.e('list_num', d + 1)} + [0.5])",
                lambda: f"round({a()}, {self.r.randint(0, 2)})",
            ]
        return self.pick(opts)()

    def e_bool(self, d):
        v = self.var("bool")
        opts = [lambda: self.pick(["True", "False"])]
        if v:
            opts += [lambda: v] * 2
        if d < 3:
            opts += [
                lambda: f"({self.e('int', d + 1)} {self.pick(['<', '<=', '==', '!=', '>', '>='])} {self.e('int', d + 1)})",
                lambda: f"({self.e('num', d + 1)} {self.pick(['<', '==', '>='])} {self.e('float', d + 1)})",
                lambda: f"({self.e('str', d + 1)} {self.pick(['<', '==', '!=', '>'])} {self.e('str', d + 1)})",
                lambda: f"({self.e('int', d + 1)} < {self.e('int', d + 1)} <= {self.e('int', d + 1)})",
                lambda: f"({self.e('bool', d + 1)} {self.pick(['and', 'or'])} {self.e('bool', d + 1)})",
                lambda: f"(not {self.e('bool', d + 1)})",
                lambda: f"({self.e('int', d + 1)} in {self.e('list_int', d + 1)})",
                lambda: f"({self.e('str', 3)} in {self.e('str', d + 1)})",
                lambda: f"({self.e('int', d + 1)} in {self.e('set_int', d + 1)})",
                lambda: f"({self.e('str', 3)} in {self.e('dict_si', d + 1)})",
                lambda: f"{self.e('str', d + 1)}.{self.pick(['isdigit', 'isalpha', 'isupper', 'islower', 'isspace', 'isalnum', 'istitle'])}()",
                lambda: f"{self.e('str', d + 1)}.{self.pick(['startswith', 'endswith'])}({self.e('str', 3)})",
                lambda: f"{self.pick(['any', 'all'])}({self.e('list_int', d + 1)})",
                lambda: f"bool({self.e(self.pick(['int', 'str', 'float', 'list_int']), d + 1)})",
                lambda: f"({self.e('list_int', d + 1)} {self.pick(['==', '<', '>='])} {self.e('list_int', d + 1)})",
                lambda: f"({self.e('tuple', d + 1)} {self.pick(['==', '<', '>'])} {self.e('tuple', d + 1)})",
            ]
        return self.pick(opts)()

    def e_str(self, d):
        v = self.var("str")
        opts = [lambda: repr(self.pick(WORDS))]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            s = lambda: self.e("str", d + 1)  # noqa: E731
            i = lambda: self.e("int", d + 1)  # noqa: E731
            sl = lambda: self.pick(["", self.small(), str(self.r.randint(-6, 6))])  # noqa: E731
            spec_i = ["", ">6", "<5", "^7", "05", "+", ",", "x", "o", "b", "X", "*>8", "-^9", "+08", "_"]
            spec_f = ["", ".2f", ".0f", ">10.3f", "e", ".3e", "g", ".3g", "%", ".1%", ",.2f", "+.1f", "10", "<9", "^12.4"]
            opts += [
                lambda: f"({s()} + {s()})",
                lambda: f"({s()} * {self.r.randint(0, 3)})",
                lambda: f"{s()}[{sl()}:{sl()}]",
                lambda: f"{s()}[{sl()}:{sl()}:{self.pick(['1', '2', '-1', '-2', '3'])}]",
                lambda: f"{s()}.{self.pick(['upper', 'lower', 'strip', 'lstrip', 'rstrip', 'title', 'capitalize', 'swapcase', 'casefold'])}()",
                lambda: f"{s()}.replace({self.e('str', 3)}, {self.e('str', 3)})",
                lambda: f"{s()}.{self.pick(['center', 'ljust', 'rjust'])}({self.r.randint(0, 12)}{self.pick(FILLS)})",
                lambda: f"{s()}.zfill({self.r.randint(0, 8)})",
                lambda: f"{self.pick(JOINERS)}.join({self.e('list_str', d + 1)})",
                lambda: f"str({self.e(self.pick(['int', 'float', 'num', 'bool', 'list_int', 'list_num', 'tuple', 'dict_si', 'list_str']), d + 1)})",
                lambda: f"repr({self.e(self.pick(['str', 'float', 'num', 'list_str', 'tuple']), d + 1)})",
                lambda: f"f\"{{{i()}:{self.pick(spec_i)}}}\"",
                lambda: f"f\"{{{self.e('float', d + 1)}:{self.pick(spec_f)}}}\"",
                lambda: f"f\"{{{self.e('num', d + 1)}:{self.pick(spec_f[:6])}}}|{{{self.e('num', d + 1)}}}\"",
                lambda: f"f\"<{{{s()}:{self.pick(['', '>8', '<6', '^9', '.2', '*^7'])}}}>\"",
                lambda: f"f\"{{{self.e(self.pick(['str', 'float', 'list_int']), d + 1)}!r}}\"",
                lambda: f"({self.pick(PCT_INT)} % {i()})",
                lambda: f"({self.pick(PCT_FLOAT)} % {self.e('float', d + 1)})",
                lambda: f"({self.pick(PCT_STR)} % {s()})",
                lambda: f"({self.pick(PCT_TWO)} % ({i()}, {s()}))",
                lambda: f"{self.pick(FORMATS)}.format({i()}, {s()})",
                lambda: f"chr(65 + {i()} % 26)",
                lambda: f"({s()} or {s()})",
                lambda: f"({s()} if {self.e('bool', d + 1)} else {s()})",
                lambda: f"{self.pick(['max', 'min'])}({s()}, {s()})",
                lambda: f"''.join(sorted({s()}))",
                lambda: f"({s()}.split({self.pick(SPLITS)}) + ['none'])[0]",
                lambda: f"{s()}.partition({self.pick(PARTS)})[{self.r.randint(0, 2)}]",
                lambda: f"str({self.e('set_int', d + 1)})",
                lambda: f"str({self.e('dict_if', d + 1)})",
            ]
        return self.pick(opts)()

    def list_of(self, et, d):
        v = self.var("list_" + et)
        opts = [lambda: "[" + ", ".join(self.e(et, 3) for _ in range(self.r.randint(0, 5))) + "]"]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            xs = lambda: self.e("list_" + et, d + 1)  # noqa: E731
            opts += [
                lambda: f"sorted({xs()}{self.pick(['', ', reverse=True'])})",
                lambda: f"{xs()}[{self.pick(['', '1', '-2', '2'])}:{self.pick(['', '3', '-1'])}]",
                lambda: f"{xs()}[::{self.pick(['-1', '2', '-2'])}]",
                lambda: f"({xs()} + {xs()})",
                lambda: f"list(reversed({xs()}))",
                lambda: f"[x for x in {xs()} if {self.pick(['x', 'not x', 'x != x'])}]",
            ]
            if et in ("int", "num", "float"):
                opts += [
                    lambda: f"[x * {self.pick(['2', '0.5', '-1', '3'])} for x in {xs()}]" if et != "int" else f"[x * 2 for x in {xs()}]",
                    lambda: f"sorted({xs()}, key=lambda q: {self.pick(['-q', 'abs(q)', 'q % 3', '(q > 2, -q)'])})",
                    lambda: f"[{self.pick(['min', 'max'])}(x, {self.e(et, 3)}) for x in {xs()}]",
                ]
            if et == "int":
                opts += [
                    lambda: f"list(range({self.r.randint(-3, 3)}, {self.r.randint(-5, 12)}, {self.pick(['1', '2', '-1', '3', '-2'])}))",
                    lambda: f"[len(w) for w in {self.e('list_str', d + 1)}]",
                    lambda: f"[i * i for i in range({self.r.randint(0, 6)}) if i % 2 == {self.r.randint(0, 1)}]",
                    lambda: f"list({self.e('set_int', d + 1)})",
                    lambda: f"sorted({self.e('dict_si', d + 1)}.values())",
                    lambda: f"[a + b for a, b in zip({xs()}, {xs()})]",
                    lambda: f"[i + x for i, x in enumerate({xs()})]",
                ]
            if et == "str":
                opts += [
                    lambda: f"{self.e('str', d + 1)}.split({self.pick(SPLITS)})",
                    lambda: f"[w.upper() for w in {xs()}]",
                    lambda: f"sorted({xs()}, key=len)",
                    lambda: f"list({self.e('str', d + 1)})",
                    lambda: f"sorted({self.e('dict_si', d + 1)})",
                    lambda: f"[str(x) for x in {self.e('list_num', d + 1)}]",
                ]
            if et == "num":
                opts += [lambda: f"{self.e('list_int', d + 1)} + {self.e('list_float', d + 1)}",
                         lambda: f"[{self.e('int', 3)}, {self.e('float', 3)}]"]
        return self.pick(opts)()

    def e_list_int(self, d):
        return self.list_of("int", d)

    def e_list_float(self, d):
        return self.list_of("float", d)

    def e_list_num(self, d):
        return self.list_of("num", d)

    def e_list_str(self, d):
        return self.list_of("str", d)

    def e_set_int(self, d):
        v = self.var("set_int")
        opts = [lambda: "{" + ", ".join(self.e("int", 3) for _ in range(self.r.randint(1, 5))) + "}",
                lambda: f"set({self.e('list_int', d + 1)})"]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            opts += [lambda: f"({self.e('set_int', d + 1)} {self.pick(['|', '&', '-', '^'])} {self.e('set_int', d + 1)})",
                     lambda: f"{{x % 5 for x in {self.e('list_int', d + 1)}}}"]
        return self.pick(opts)()

    def e_dict_si(self, d):
        v = self.var("dict_si")
        opts = [lambda: "{" + ", ".join(f"{self.e('str', 3)}: {self.e('int', 3)}" for _ in range(self.r.randint(0, 4))) + "}"]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            opts += [lambda: f"{{w: len(w) for w in {self.e('list_str', d + 1)}}}",
                     lambda: f"{{w: i for i, w in enumerate({self.e('list_str', d + 1)})}}"]
        return self.pick(opts)()

    def e_dict_if(self, d):
        v = self.var("dict_if")
        opts = [lambda: "{" + ", ".join(f"{self.e('int', 3)}: {self.e('num', 3)}" for _ in range(self.r.randint(0, 4))) + "}"]
        if v:
            opts += [lambda: v] * 3
        if d < 3:
            opts += [lambda: f"{{x: x / 2 for x in {self.e('list_int', d + 1)}}}",
                     lambda: f"{{x % 4: x for x in {self.e('list_num', d + 1)}}}"]
        return self.pick(opts)()

    def e_tuple(self, d):
        v = self.var("tuple")
        opts = [lambda: f"({self.e('int', d + 1)}, {self.e('str', d + 1)})"]
        if v:
            opts += [lambda: v] * 3
        return self.pick(opts)()

    # ----- statements

    TYPES = ["int", "float", "num", "bool", "str", "list_int", "list_float", "list_num", "list_str", "set_int",
             "dict_si", "dict_if", "tuple"]

    def assign(self):
        t = self.pick(self.TYPES)
        target = self.var(t) if self.chance(0.4) else None
        rhs = self.e(t)
        name = target or self.fresh(t)
        return [f"{name} = {rhs}"]

    def stmt(self, ind=0):
        k = self.r.random()
        if k < 0.25:
            return self.assign()
        if k < 0.45:
            ts = [self.pick(self.TYPES) for _ in range(self.r.randint(1, 3))]
            args = ", ".join(self.e(t) for t in ts)
            kw = self.pick(["", "", "", ", sep='|'", ", end=';\\n'", ", sep=''"])
            return [f"print({args}{kw})"]
        if k < 0.55:
            v = self.var("int") or self.var("num") or self.var("float")
            if not v:
                return self.assign()
            t = self.vars[v]
            op = self.pick(["+=", "-=", "*="] + (["//=", "%="] if t == "int" else []))
            vt = "float" if t != "int" and self.chance(0.5) else "int"  # an int stays an int: see the num block
            val = self.e(vt)
            if op in ("//=", "%="):
                val = f"({val} % 6 + 1)"
            return [f"{v} {op} {val}", f"print({v!r}, {v})"]
        if k < 0.65:
            xs = self.var("list_int") or self.var("list_num") or self.var("list_str") or self.var("list_float")
            if not xs:
                return self.assign()
            et = self.vars[xs][5:]
            ops = [f"{xs}.append({self.e(et)})", f"{xs}.extend({self.e('list_' + et)})",
                   f"{xs}.insert({self.e('int')}, {self.e(et)})", f"if {xs}:\n    {xs}.pop()",
                   f"if {xs}:\n    {xs}[{self.e('int')} % len({xs})] = {self.e(et)}", f"{xs}.sort()",
                   f"{xs}.reverse()", f"if {xs}:\n    del {xs}[{self.e('int')} % len({xs})]",
                   f"print({xs}.count({self.e(et)}), {self.e(et)} in {xs})"]
            if et != "str":
                ops.append(f"{xs}.sort(key=lambda q: -q, reverse={self.pick(['True', 'False'])})")
            return [self.pick(ops), f"print({xs})"]
        if k < 0.72:
            dv = self.var("dict_si")
            if dv:
                key = self.e("str")
                ops = [f"{dv}[{key}] = {self.e('int')}", f"{dv}[{key}] = {dv}.get({key}, 0) + 1",
                       f"if {key} in {dv}:\n    del {dv}[{key}]", f"print({dv}.pop({key}, -1))",
                       f"{dv}.setdefault({key}, {self.e('int')})",
                       f"for kk, vv in {dv}.items():\n    print(kk, vv)"]
                return [self.pick(ops), f"print({dv}, len({dv}))"]
            df = self.var("dict_if")
            if df:
                key = self.e("int")
                ops = [f"{df}[{key}] = {df}.get({key}, 0) + {self.e('float')}", f"{df}[{key}] = {self.e('num')}",
                       f"print({df}.get({key}, 0), sum({df}.values()) if {df} else 0)"]
                return [self.pick(ops), f"print({df})"]
            return self.assign()
        if k < 0.77:
            sv = self.var("set_int")
            if not sv:
                return self.assign()
            return [self.pick([f"{sv}.add({self.e('int')})", f"{sv}.discard({self.e('int')})",
                               f"{sv} |= {self.e('set_int')}", f"{sv} -= {self.e('set_int')}"]),
                    f"print({sv}, sorted({sv}), len({sv}))"]
        if k < 0.87 and ind < 2:
            body = self.block(ind + 1)
            loop = self.pick([f"for qi{ind} in range({self.r.randint(0, 5)}):",
                              f"for qw{ind} in {self.e('list_str')}:",
                              f"for qx{ind} in {self.e('list_num')}:",
                              f"for qj{ind}, qy{ind} in enumerate({self.e('list_int')}):"])
            return [loop] + ["    " + ln for b in body for ln in b.split("\n")]
        if k < 0.95 and ind < 2:
            body = self.block(ind + 1)
            other = self.block(ind + 1) if self.chance(0.5) else []
            out = [f"if {self.e('bool')}:"] + ["    " + ln for b in body for ln in b.split("\n")]
            if other:
                out += ["else:"] + ["    " + ln for b in other for ln in b.split("\n")]
            return out
        v = self.fresh("num")
        self.vars[v] = "num"
        return [f"{v} = {self.e('int')}", f"print({v})", f"{v} += {self.e('float')}", f"print({v}, [{v}, 1, 2.0])"]

    def block(self, ind):
        before = dict(self.vars)
        out = []
        for _ in range(self.r.randint(1, 3)):
            out += self.stmt(ind)
        # names first bound inside a block may be unbound after it in Python: forget them
        self.vars = {k: self.vars[k] for k in before}
        return out

    def program(self, n):
        head = ["import math", ""]
        stmts = []
        for _ in range(n):
            stmts.append("\n".join(self.stmt()))
        return head, stmts


def render(head, stmts):
    return "\n".join(head + stmts) + "\n"


# ---------- running

def outcome(cmd, path, timeout=120):
    try:
        r = subprocess.run(cmd + [path], capture_output=True, timeout=timeout, cwd=os.path.dirname(path))
    except subprocess.TimeoutExpired:
        return ("timeout", b"", ""), ""
    err = r.stderr.decode(errors="replace")
    lines = [ln for ln in err.splitlines() if ln.strip() and not ln.startswith("flint:")]
    return (r.returncode, r.stdout, lines[-1] if lines and r.returncode else ""), err


def check(src, workdir):
    """(python outcome, flint outcome, native?) for program text `src`."""
    path = os.path.join(workdir, "prog.py")
    with open(path, "w") as f:
        f.write(src)
    want, _ = outcome([sys.executable], path, timeout=10)
    if want[0] == "timeout":  # too slow to be a useful test (lists that double in nested loops)
        return want, want, ""
    env_report = {**os.environ, "FLINT_REPORT": "1"}
    try:
        r = subprocess.run([sys.executable, "-m", "flintlang", "run", path], capture_output=True, timeout=60,
                           cwd=workdir, env=env_report)
        err = r.stderr.decode(errors="replace")
        lines = [ln for ln in err.splitlines() if ln.strip() and not ln.startswith("flint:")]
        got = (r.returncode, r.stdout, lines[-1] if lines and r.returncode else "")
    except subprocess.TimeoutExpired:
        got, err = ("timeout", b"", ""), ""
    hybrid = ""
    for ln in err.splitlines():
        if "stays hybrid" in ln:
            hybrid = ln.split("stays hybrid", 1)[1].strip(" ()")
    return want, got, hybrid


def differs(head, stmts, workdir, kind):
    """Still a difference, with Python failing (or not) in the same way as the original program."""
    want, got, _ = check(render(head, stmts), workdir)
    return want != got and want[0] != "timeout" and want[2].split(":")[0] == kind


def backend_fails(head, stmts, workdir):
    path = os.path.join(workdir, "prog.py")
    with open(path, "w") as f:
        f.write(render(head, stmts))
    r = subprocess.run([sys.executable, "-m", "flintlang", "build", path, "-o", os.path.join(workdir, "prog")],
                       capture_output=True, text=True, timeout=300)
    return "C++ backend rejected" in r.stderr


def minimize(head, stmts, still):
    """Removes statements while `still(head, stmts)` holds."""
    changed = True
    while changed:
        changed = False
        size = max(1, len(stmts) // 2)
        while size >= 1:
            i = 0
            while i < len(stmts):
                trial = stmts[:i] + stmts[i + size:]
                if trial and still(head, trial):
                    stmts, changed = trial, True
                else:
                    i += size
            size //= 2
    return stmts


def one(args):
    seed, nstmts, keep = args
    g = Gen(random.Random(seed))
    head, stmts = g.program(nstmts)
    with tempfile.TemporaryDirectory(prefix="flintfuzz") as wd:
        want, got, hybrid = check(render(head, stmts), wd)
        if want[0] == "timeout":
            return seed, "skip", hybrid, None
        if want == got:
            if "C++ backend rejected" in hybrid:  # the same answer, but a compiler bug kept it from running natively
                small = stmts if keep else minimize(head, list(stmts), lambda h, s: backend_fails(h, s, wd))
                return seed, "backend", hybrid, render(head, small)
            return seed, "same", hybrid, None
        kind = want[2].split(":")[0]
        small = stmts if keep else minimize(head, list(stmts), lambda h, s: differs(h, s, wd, kind))
        w2, g2, _ = check(render(head, small), wd)
        return seed, "diff", hybrid, (render(head, small), w2, g2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=600)
    ap.add_argument("--count", type=int, default=0, help="stop after this many programs (0: run for --seconds)")
    ap.add_argument("--seed", type=int, default=int(time.time()))
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--stmts", type=int, default=25)
    ap.add_argument("--keep", action="store_true", help="save differing programs without minimizing them")
    a = ap.parse_args()
    os.makedirs(FOUND, exist_ok=True)
    t0, ran, same, diffs, native, backend = time.time(), 0, 0, 0, 0, 0
    reasons = {}
    seed = a.seed
    print(f"fuzz: seed {a.seed}, {a.jobs} jobs", flush=True)
    with cf.ProcessPoolExecutor(a.jobs) as ex:
        pending = set()
        while True:
            more = (a.count == 0 and time.time() - t0 < a.seconds) or (a.count and seed - a.seed < a.count)
            while more and len(pending) < a.jobs * 2:
                pending.add(ex.submit(one, (seed, a.stmts, a.keep)))
                seed += 1
                more = (a.count == 0 and time.time() - t0 < a.seconds) or (a.count and seed - a.seed < a.count)
            if not pending:
                break
            done, pending = cf.wait(pending, return_when=cf.FIRST_COMPLETED)
            for f in done:
                s, verdict, hybrid, info = f.result()
                if verdict == "skip":
                    continue
                ran += 1
                if hybrid:
                    key = hybrid.split(": ", 2)[-1][:70]
                    reasons[key] = reasons.get(key, 0) + 1
                else:
                    native += 1
                if verdict == "backend":
                    backend += 1
                    with open(os.path.join(FOUND, f"backend-seed{s}.py"), "w") as fh:
                        fh.write(info)
                if verdict in ("same", "backend"):
                    same += 1
                    continue
                diffs += 1
                src, want, got = info
                out = os.path.join(FOUND, f"seed{s}.py")
                with open(out, "w") as fh:
                    fh.write(f"# python: {want!r}\n# flint:  {got!r}\n" + src)
                print(f"DIFF seed {s} -> {out}", flush=True)
    print(f"fuzz: {ran} programs in {time.time() - t0:.0f}s, {native} compiled whole, {same} same, {diffs} differ"
          + (f", {backend} hit a C++ backend error (saved as found/backend-*.py)" if backend else ""))
    if reasons:
        print("hybrid (not a difference, just not native):")
        for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])[:15]:
            print(f"  {v:5d}  {k}")
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
