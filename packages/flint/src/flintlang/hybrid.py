"""Runs any Python program with CPython, compiling loop-heavy top-level functions to native code.

`flint run app.py` uses this when the whole program cannot be compiled natively (classes, exceptions,
libraries, ...). Each top-level function that contains a loop is wrapped; on its first call the
argument types are read off the actual values, and the function (plus the top-level functions it
calls) is compiled into a CPython extension for that signature. Anything that does not fit stays in
CPython: a function that mutates its arguments or shares mutable globals, non-ASCII strings, ints
beyond 64 bits (checked on every operation), or any construct Flint cannot compile.

  flint run app.py [args]      FLINT_REPORT=1 prints what ran natively, and why not

Library code uses the same machinery through `@flintlang.jit`.
"""
import ast
import builtins
import hashlib
import io
import json
import os
import sys

from flintlang import compiler as flintc

HERE = os.path.dirname(os.path.abspath(__file__))

MUTATORS = {"append", "extend", "insert", "pop", "remove", "sort", "reverse", "clear", "add", "discard",
            "update", "setdefault", "popleft", "appendleft", "__setitem__"}
REPORT = os.environ.get("FLINT_REPORT") == "1"
_RUNTIME_HASH = flintc.version_hash()


class Frozen(tuple):
    """An immutable list for jit functions, made by freeze(): converted to native form on its first native
    call and reused by later calls, instead of being converted on every call."""

    def __repr__(self):
        return "freeze(" + repr(list(self)) + ")"


def freeze(xs):
    """A read-only copy of the list `xs` that jit-compiled functions can keep in native form between calls.

    It is a tuple (index it, slice it, iterate it, take its len); nested lists are frozen too. Elements
    must be ints, floats, strs, bools, bytes or tuples of them, so nothing inside can change.
    """
    out = []
    for x in xs:
        if type(x) is list or type(x) is Frozen:
            x = freeze(x)
        elif not _immutable(x):
            raise TypeError(f"freeze() needs ints, floats, strs, bools, bytes, tuples or lists of them, not {type(x).__name__}")
        out.append(x)
    return Frozen(out)


def _immutable(x):
    if type(x) in (int, float, str, bool, bytes):
        return True
    return type(x) is tuple and all(_immutable(y) for y in x)


def type_sig(v):
    """The Flint annotation for a runtime value, or None if it has no compiled equivalent."""
    if type(v) is Frozen:
        if not v:
            return None
        e = type_sig(v[0])
        return None if e is None else f"list[{e}]"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int" if -2**63 <= v < 2**63 else None
    if isinstance(v, float):
        return "float"
    if isinstance(v, str):
        return "str" if v.isascii() else None
    if type(v) is bytes:
        return "bytes"
    if isinstance(v, (list, set)) and type(v) in (list, set):
        if not v:
            return None
        e = type_sig(next(iter(v)))
        return None if e is None else f"{type(v).__name__}[{e}]"
    if type(v) is dict:
        if not v:
            return None
        k, x = next(iter(v.items()))
        ks, xs = type_sig(k), type_sig(x)
        return None if ks is None or xs is None else f"dict[{ks}, {xs}]"
    if type(v) is tuple and v:
        parts = [type_sig(x) for x in v]
        return None if None in parts else "tuple[" + ", ".join(parts) + "]"
    return None


def has_loop(fn):
    return any(isinstance(n, (ast.For, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp))
               for n in ast.walk(fn))


def called_names(fn):
    return {n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


def mutated_params(fn, fns):
    """Indexes of fn's parameters it may change, directly, through an alias, or by passing them to a function that does."""
    out = set()
    for i, a in enumerate(fn.args.args):
        if mutates_params(fn, {a.arg}, fns):
            out.add(i)
    return out


def mutates_params(fn, tainted=None, fns=None, seen=None):
    """True if fn may change a container named in `tainted` (default: all its parameters)."""
    seen = (seen or set()) | {fn.name}
    if fns:
        for n in ast.walk(fn):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in fns and n.func.id not in seen:
                callee = fns[n.func.id]
                for i, a in enumerate(n.args):
                    if isinstance(a, ast.Name) and a.id in (tainted or {x.arg for x in fn.args.args}) \
                            and i < len(callee.args.args) \
                            and mutates_params(callee, {callee.args.args[i].arg}, fns, seen):
                        return True
    tainted = set(tainted) if tainted is not None else {a.arg for a in fn.args.args}
    changed = True
    while changed:
        changed = False
        for n in ast.walk(fn):
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Name) and n.value.id in tainted:
                for t in n.targets:
                    if isinstance(t, ast.Name) and t.id not in tainted:
                        tainted.add(t.id)
                        changed = True
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in MUTATORS:
            if isinstance(n.func.value, ast.Name) and n.func.value.id in tainted:
                return True
            if isinstance(n.func.value, ast.Subscript) and isinstance(n.func.value.value, ast.Name) \
                    and n.func.value.value.id in tainted:
                return True
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AugAssign) else \
            n.targets if isinstance(n, ast.Delete) else []
        for t in targets:
            base = t
            while isinstance(base, (ast.Subscript, ast.Attribute)):
                base = base.value
                if isinstance(base, ast.Name) and base.id in tainted:
                    return True
    return False


_warned = set()


def warn_once(msg):
    if msg not in _warned:
        _warned.add(msg)
        sys.stderr.write(msg + "\n")


_headers = None


def has_python_headers():
    global _headers
    if _headers is None:
        import sysconfig
        _headers = os.path.exists(os.path.join(sysconfig.get_paths()["include"], "Python.h"))
    return _headers


def inlinable(v):
    """A global's value as source, if it is inlined into native code as a constant (else None):
    ints, floats, strs and bools, and tuples of them, which cannot change."""
    if type(v) in (int, float, str, bool, tuple) and type_sig(v):
        r = repr(v)
        try:
            if ast.literal_eval(r) == v:
                return r
        except (ValueError, SyntaxError):  # inf, nan
            pass
    return None


def describe(v):
    """Why a module global does not reach native code, for the hybrid report."""
    if callable(v) and getattr(v, "__name__", None):
        return "a function"
    t = type(v).__name__
    if type(v) in (list, dict, set):
        return f"a {t}, which native code may not share with Python"
    return f"a {t}"


class Decisions:
    """What compiling each function of one source file gave last time, so a restart skips the analysis.

    Keyed by the file (path, mtime, size), the Flint version and the Python version. An entry also
    records the module globals the function's code reads and the constants inlined from them, so a
    different global value means a fresh compile, never a stale extension.
    """

    def __init__(self, path):
        self.data, self.file = {}, None
        try:
            st = os.stat(path)
        except OSError:
            return
        key = f"{os.path.abspath(path)}|{st.st_mtime_ns}|{st.st_size}|{_RUNTIME_HASH}|{sys.version}"
        self.file = os.path.join(flintc.CACHE, "hybrid-" + hashlib.sha1(key.encode()).hexdigest()[:16] + ".json")
        try:
            with open(self.file) as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            pass

    def get(self, name, sig, g):
        e = self.data.get(f"{name}{sig}")
        if e is None or [inlinable(g[n]) if n in g else None for n in e["globals"]] != e["consts"]:
            return None
        return e["result"]

    def put(self, name, sig, g, names, result):
        if self.file is None:
            return
        self.data[f"{name}{sig}"] = {"globals": names, "consts": [inlinable(g[n]) if n in g else None for n in names],
                                     "result": result}
        try:
            os.makedirs(flintc.CACHE, exist_ok=True)
            tmp = f"{self.file}.{os.getpid()}"
            with open(tmp, "w") as f:
                json.dump(self.data, f)
            os.replace(tmp, self.file)
        except OSError:
            pass


def is_jit(d):
    return (isinstance(d, ast.Name) and d.id == "jit") or (isinstance(d, ast.Attribute) and d.attr == "jit")


class Hybrid:
    def __init__(self, path, tree):
        self.path = path
        self.tree = tree
        self.defs = {s.name: s for s in tree.body if isinstance(s, ast.FunctionDef)}
        for f in self.defs.values():
            f.decorator_list = [d for d in f.decorator_list if not is_jit(d)]
        self.imports = [s for s in tree.body if isinstance(s, (ast.Import, ast.ImportFrom))
                        and not (getattr(s, "module", None) or s.names[0].name).startswith("flintlang")]
        self.globals = None
        self.stdin_data = None
        self.report = {}
        self.decisions = Decisions(path)
        self.deps = {}
        self.outlining = False   # flint run: functions that stay in Python get their loops outlined
        self.py_impls = {}       # function name -> the Python function to run when it is not native
        self.loops = {}          # synthetic loop function -> (function, line)
        import copy
        self.originals = {n: copy.deepcopy(f) for n, f in self.defs.items()}

    def stdin(self):
        if self.stdin_data is None:
            self.stdin_data = sys.stdin.buffer.read()
        return self.stdin_data

    def replay_stdin(self):
        if self.stdin_data is not None:
            sys.stdin = io.TextIOWrapper(io.BytesIO(self.stdin_data))
            self.stdin_data = None

    def closure(self, name):
        seen, todo = set(), [name]
        while todo:
            n = todo.pop()
            if n in seen or n not in self.defs:
                continue
            seen.add(n)
            todo.extend(called_names(self.defs[n]))
        return [self.defs[n] for n in self.defs if n in seen]

    def compile(self, name, sig):
        if not has_python_headers():
            warn_once(f"flint: {sys.executable} has no Python.h, so nothing compiles natively and everything runs "
                      "in plain Python. Use a Python with development headers (python.org, Homebrew or uv).")
            return self.no(name, sig, "this Python has no development headers (Python.h)")
        known = self.decisions.get(name, sig, self.globals)
        if known is not None:
            how, _, what = known.partition(":")
            if how == "python":
                return self.no(name, sig, what)
            if os.path.exists(what):
                return self.load(name, sig, what, self.decisions.data[f"{name}{sig}"]["globals"])
        names = []
        impl = self.analyse_and_build(name, sig, names)
        if isinstance(impl, str):
            self.decisions.put(name, sig, self.globals, names, "native:" + impl)
            return self.load(name, sig, impl, names)
        if impl is not None:  # a backend failure: not remembered, so it is reported again next time
            return None
        self.decisions.put(name, sig, self.globals, names, "python:" + self.report[(name, sig)][len("python: "):])
        return None

    def load(self, name, sig, so, names):
        import importlib.util
        modname = os.path.basename(so).split(".")[0]
        spec = importlib.util.spec_from_file_location(modname, so)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.report[(name, sig)] = "native"
        # The values inlined as constants: if Python rebinds one of these globals, recompile.
        self.deps[(name, sig)] = [(n, self.globals[n]) for n in names if n in self.globals and inlinable(self.globals[n])]
        return getattr(m, name)

    def analyse_and_build(self, name, sig, names):
        """The extension's path, None if the function stays in Python, or False on a backend failure.
        Fills `names` with the globals the compiled code reads."""
        fns = self.closure(name)
        by_name = {f.name: f for f in fns}
        # Only containers that come from Python matter: callees may change what the compiled code created itself.
        if mutates_params(self.defs[name], None, by_name):
            return self.no(name, sig, f"{name}() changes a container it was given")
        for f in fns:
            if f.decorator_list:
                return self.no(name, sig, f"{f.name}() is decorated")
            if any(isinstance(n, ast.Global) for n in ast.walk(f)):
                return self.no(name, sig, f"{f.name}() rebinds a global")
        fn_names = {f.name for f in fns}
        consts, known = [], {}
        names.extend(sorted({n.id for f in fns for n in ast.walk(f) if isinstance(n, ast.Name)} - fn_names))
        for gname in names:
            v = self.globals.get(gname, None)
            if gname in self.globals and inlinable(v):
                consts.append(ast.parse(f"{gname} = {inlinable(v)}").body[0])
            elif gname in self.globals:
                known[gname] = describe(v)
        target = ast.parse(ast.unparse(self.defs[name])).body[0] if hasattr(ast, "unparse") else None
        if target is None:
            return self.no(name, sig, "needs Python 3.9+")
        for a, t in zip(target.args.args, sig):
            a.annotation = ast.parse(t, mode="eval").body
        others = [ast.parse(ast.unparse(f)).body[0] for f in fns if f.name != name]
        for f in [target] + others:
            f.decorator_list = []
        mod = ast.Module(body=list(self.imports) + consts + [target] + others, type_ignores=[])
        key = hashlib.sha1((ast.dump(mod) + repr(sorted(known.items())) + _RUNTIME_HASH).encode()).hexdigest()[:16]
        modname = f"flx_{key}"
        import sysconfig
        so = os.path.join(flintc.CACHE, modname + (sysconfig.get_config_var("EXT_SUFFIX") or ".so"))
        failed = os.path.join(flintc.CACHE, modname + ".unsupported")
        def where(line, msg):  # the cached line is relative to the def, which may sit elsewhere in this file
            return f"line {int(line) + self.defs[name].lineno}: {msg}" if line != "" else msg
        if os.path.exists(failed):  # same code, same Flint: it failed last time, so skip straight to Python
            with open(failed) as f:
                line, _, msg = f.read().partition("\t")
            return self.no(name, sig, where(line, msg))
        try:
            if not os.path.exists(so):
                so = flintc.build_ext(flintc.ext_cpp(mod, modname, [name], known), modname)
        except flintc.FlintError as e:
            line = str(e.line - target.lineno) if e.line else ""
            os.makedirs(flintc.CACHE, exist_ok=True)
            with open(failed, "w") as f:
                f.write(f"{line}\t{e.msg}")
            return self.no(name, sig, where(line, e.msg))
        except Exception as e:  # noqa: BLE001 - a backend failure must not break the program
            # Unlike an unsupported construct, this is Flint's fault: say so even without FLINT_REPORT.
            warn_once(f"flint: internal error compiling {name}(); it runs in Python (please report it: "
                      f"https://github.com/okarin1511/flintlang/issues)\n  {str(e).splitlines()[0]}")
            self.no(name, sig, str(e).splitlines()[0])
            return False
        return so

    def no(self, name, sig, why):
        self.report[(name, sig)] = "python: " + why
        return None

    def python_impl(self, name, fn):
        """The function to run in CPython: `fn`, or with its loops outlined (see outline.py)."""
        impl = self.py_impls.get(name)
        if impl is not None:
            return impl
        impl = self.py_impls[name] = fn
        if not self.outlining or name not in self.originals:
            return impl
        import copy
        from flintlang import outline
        node = copy.deepcopy(self.originals[name])
        loops = outline.outline(node)
        if not loops:
            return impl
        for f, line in loops:
            self.defs[f.name] = f
            self.loops[f.name] = (name, line)
            ns = {}
            exec(compile(ast.Module(body=[f], type_ignores=[]), self.path, "exec"), self.globals, ns)
            self.globals[f.name] = self.wrap(ns[f.name], f.name)
        node.decorator_list = []
        ns = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), self.path, "exec"), self.globals, ns)
        new = ns[name]
        new.__defaults__, new.__kwdefaults__ = fn.__defaults__, fn.__kwdefaults__  # the same default objects
        impl = self.py_impls[name] = new
        return impl

    def wrap(self, fn, name):
        cache = {}
        hybrid = self
        orig = fn

        def call(*args, **kw):
            fn = hybrid.python_impl(name, orig) if hybrid.outlining else orig
            if kw:
                return fn(*args, **kw)
            sig = tuple(type_sig(a) for a in args)
            if None in sig:
                return fn(*args)
            impl = cache.get(sig, False)
            if impl:
                deps = hybrid.deps.get((name, sig))
                if deps and any(hybrid.globals.get(n, deps) is not v for n, v in deps):
                    impl = False  # a global it inlined was rebound: compile again for the new value
            if impl is False:
                impl = cache[sig] = hybrid.compile(name, sig)
            if impl is None:
                return fn(*args)
            try:
                return impl(*args)
            except RuntimeError as e:
                if not str(e).startswith("__flint_fallback__"):
                    raise
                hybrid.replay_stdin()
                why = str(e).partition(": ")[2] or "unknown"
                hybrid.report[(name, sig)] = f"native, but a call fell back to python ({why})"
                return fn(*args)
        call.__name__ = name
        call.__wrapped__ = fn
        return call


_modules = {}


def jit(fn):
    """Decorator for library code: fn compiles natively on its first call for each argument
    signature, and runs as plain Python whenever it cannot (same rules as `flint run`)."""
    mod = sys.modules[fn.__module__]
    h = _modules.get(mod.__name__)
    if h is None:
        import inspect
        path = inspect.getsourcefile(fn)
        with open(path) as f:
            h = _modules[mod.__name__] = Hybrid(path, ast.parse(f.read(), filename=path))
        h.globals = mod.__dict__
    return h.wrap(fn, fn.__name__)


def jit_report():
    """{(module, function, signature): 'native' or 'python: <why>'} for every jit call so far."""
    return {(m, name, sig): how for m, h in _modules.items() for (name, sig), how in h.report.items()}


def main(argv):
    path = argv[0]
    if REPORT and os.environ.get("FLINT_RERUN_WHY"):
        sys.stderr.write(f"flint: the native build stopped before any output ({os.environ['FLINT_RERUN_WHY']}); "
                         "running it in Python instead\n")
    with open(path) as f:
        src = f.read()
    tree = ast.parse(src, filename=path)
    h = Hybrid(path, tree)
    body = []
    for s in tree.body:
        body.append(s)
        if isinstance(s, ast.FunctionDef) and has_loop(s) and not s.decorator_list:
            body.append(ast.parse(f"{s.name} = __flint_wrap__({s.name}, {s.name!r})").body[0])
    run_tree = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
    g = {"__name__": "__main__", "__file__": path, "__builtins__": builtins}
    h.globals = g
    h.outlining = os.environ.get("FLINT_OUTLINE", "1") != "0"
    builtins.__flint_wrap__ = h.wrap
    builtins.__flint_stdin__ = h.stdin
    sys.argv = [path] + argv[1:]
    sys.path.insert(0, os.path.dirname(os.path.abspath(path)))
    try:
        exec(compile(run_tree, path, "exec"), g)
    except (SystemExit, KeyboardInterrupt):
        raise
    except BaseException as e:  # noqa: BLE001 - print it as Python would, without Flint's own frames
        tb = e.__traceback__
        while tb is not None and tb.tb_frame.f_code.co_filename != path:
            tb = tb.tb_next
        import traceback
        traceback.print_exception(type(e), e, tb or e.__traceback__)
        sys.exit(1)
    finally:
        sys.stdout.flush()
        if REPORT:
            for (name, sig), how in sorted(h.report.items()):
                if name in h.loops:
                    fn, line = h.loops[name]
                    sys.stderr.write(f"flint: {fn}: loop at line {line} ({', '.join(sig)}) -> {how}\n")
                else:
                    sys.stderr.write(f"flint: {name}({', '.join(sig)}) -> {how}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
