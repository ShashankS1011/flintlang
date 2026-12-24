"""Runs any Python program with CPython, compiling loop-heavy top-level functions to native code.

`flint run app.py` uses this when the whole program cannot be compiled natively (classes, exceptions,
libraries, ...). Each top-level function that contains a loop is wrapped; on its first call the
argument types are read off the actual values, and the function (plus the top-level functions it
calls) is compiled into a CPython extension for that signature. When a function cannot compile
whole, its outermost loops are outlined one by one and each loop that can compile on its own runs
natively while the rest of the function stays in CPython. Anything that does not fit stays in
CPython: a function or loop that mutates containers it was given or shares mutable globals,
non-ASCII strings, ints beyond 64 bits (checked on every operation), or any construct Flint
cannot compile.

  flint run app.py [args]      FLINT_REPORT=1 prints what ran natively, and why not

Library code uses the same machinery through `@flintlang.jit`.
"""
import ast
import builtins
import copy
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


def type_sig(v):
    """The Flint annotation for a runtime value, or None if it has no compiled equivalent."""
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


# Loop outlining: when a function cannot compile whole, an outermost loop may still compile on
# its own. The loop becomes a synthetic function. Values the loop reads from the enclosing
# function become parameters, and values it assigns that are read later become results. The
# enclosing function keeps running in Python and calls the synthetic function where the loop was.
# A loop is only outlined when that split preserves Python meaning on every path, including the
# path where the loop body never runs.

_SAFE_BUILTINS = {"abs", "any", "all", "bool", "chr", "dict", "divmod", "enumerate", "float", "int",
                  "iter", "len", "list", "map", "max", "min", "next", "ord", "pow", "print", "range",
                  "repr", "reversed", "round", "set", "sorted", "str", "sum", "tuple", "zip"}
_SAFE_METHODS = {"copy", "count", "difference", "get", "index", "intersection", "isdisjoint",
                 "issubset", "issuperset", "items", "keys", "symmetric_difference", "union", "values"}
_IMMEDIATE = {"all", "any", "dict", "list", "max", "min", "set", "sorted", "sum", "tuple"}


def _param_names(fn):
    a = fn.args
    names = [x.arg for x in list(getattr(a, "posonlyargs", [])) + list(a.args) + list(a.kwonlyargs)]
    if a.vararg:
        names.append(a.vararg.arg)
    if a.kwarg:
        names.append(a.kwarg.arg)
    return names


def _target_names(t):
    if isinstance(t, ast.Name):
        return [t.id]
    if isinstance(t, (ast.Tuple, ast.List)):
        return [n for e in t.elts for n in _target_names(e)]
    if isinstance(t, ast.Starred):
        return _target_names(t.value)
    return []


def _declared(fn):
    glob, nonloc = set(), set()
    stack = list(fn.body)
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(n, ast.Global):
            glob.update(n.names)
        elif isinstance(n, ast.Nonlocal):
            nonloc.update(n.names)
        stack.extend(ast.iter_child_nodes(n))
    return glob, nonloc


def _assigned_in(node):
    """Names bound in this scope, in first binding order. Nested scopes bind only their own name."""
    out = []

    def add(name):
        if name and name not in out:
            out.append(name)

    def visit(n):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            for d in n.decorator_list:
                visit(d)
            if isinstance(n, ast.ClassDef):
                for b in n.bases:
                    visit(b)
                for k in n.keywords:
                    visit(k.value)
            else:
                for d in list(n.args.defaults) + [d for d in n.args.kw_defaults if d]:
                    visit(d)
            add(n.name)
            return
        if isinstance(n, ast.Lambda):
            for d in list(n.args.defaults) + [d for d in n.args.kw_defaults if d]:
                visit(d)
            return
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            for g in n.generators:
                visit(g.iter)
                for cond in g.ifs:
                    visit(cond)
            visit(n.key if isinstance(n, ast.DictComp) else n.elt)
            if isinstance(n, ast.DictComp):
                visit(n.value)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            add(n.id)
        elif isinstance(n, ast.Import):
            for a in n.names:
                add(a.asname or a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom):
            for a in n.names:
                add(a.asname or a.name)
        elif isinstance(n, ast.ExceptHandler):
            add(n.name)
        for c in ast.iter_child_nodes(n):
            visit(c)

    visit(node)
    return out


def _assigned_in_block(stmts):
    out = []
    for stmt in stmts:
        for name in _assigned_in(stmt):
            if name not in out:
                out.append(name)
    return out


def _fn_locals(fn):
    glob, nonloc = _declared(fn)
    return (set(_param_names(fn)) | set(_assigned_in_block(fn.body))) - glob - nonloc


def _has_break(loop):
    stack = list(loop.body)
    while stack:
        n = stack.pop()
        if isinstance(n, ast.Break):
            return True
        if isinstance(n, (ast.For, ast.AsyncFor, ast.While, ast.FunctionDef, ast.AsyncFunctionDef,
                          ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(n))
    return False


def _external_block(stmts, definite, reads):
    for s in stmts:
        definite = _external(s, definite, reads)
    return definite


def _external(node, definite, reads):
    """Collect reads of names not definitely assigned yet, and return the definitely assigned set
    after node. Branch and loop body assignments only count when every path assigns them."""
    definite = set(definite)
    if isinstance(node, ast.Name):
        if isinstance(node.ctx, ast.Load):
            if node.id not in definite and node.id not in reads:
                reads.append(node.id)
        elif isinstance(node.ctx, ast.Store):
            definite.add(node.id)
        elif isinstance(node.ctx, ast.Del):
            if node.id not in definite and node.id not in reads:
                reads.append(node.id)
            definite.discard(node.id)
        return definite
    if isinstance(node, ast.Lambda):
        for d in list(node.args.defaults) + [d for d in node.args.kw_defaults if d]:
            definite = _external(d, definite, reads)
        _external(node.body, definite | set(_param_names(node)), reads)
        return definite
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
        bound = set(definite)
        for g in node.generators:
            _external(g.iter, bound, reads)
            bound |= set(_target_names(g.target))
            for cond in g.ifs:
                _external(cond, bound, reads)
        if isinstance(node, ast.DictComp):
            _external(node.key, bound, reads)
            _external(node.value, bound, reads)
        else:
            _external(node.elt, bound, reads)
        return definite
    if isinstance(node, ast.NamedExpr):
        definite = _external(node.value, definite, reads)
        definite.add(node.target.id)
        return definite
    if isinstance(node, ast.BoolOp):
        definite = _external(node.values[0], definite, reads)
        for v in node.values[1:]:
            _external(v, definite, reads)
        return definite
    if isinstance(node, ast.IfExp):
        definite = _external(node.test, definite, reads)
        _external(node.body, definite, reads)
        _external(node.orelse, definite, reads)
        return definite
    if isinstance(node, ast.Assign):
        definite = _external(node.value, definite, reads)
        for t in node.targets:
            _external_target(t, definite, reads)
            definite |= set(_target_names(t))
        return definite
    if isinstance(node, ast.AugAssign):
        if isinstance(node.target, ast.Name):
            if node.target.id not in definite and node.target.id not in reads:
                reads.append(node.target.id)
        else:
            _external_target(node.target, definite, reads)
        definite = _external(node.value, definite, reads)
        definite |= set(_target_names(node.target))
        return definite
    if isinstance(node, ast.AnnAssign):
        if node.value is not None:
            definite = _external(node.value, definite, reads)
            _external_target(node.target, definite, reads)
            definite |= set(_target_names(node.target))
        return definite
    if isinstance(node, (ast.For, ast.AsyncFor)):
        definite = _external(node.iter, definite, reads)
        _external_block(node.body, definite | set(_target_names(node.target)), reads)
        after_else = _external_block(node.orelse, definite, reads)
        return after_else if node.orelse and not _has_break(node) else definite
    if isinstance(node, ast.While):
        definite = _external(node.test, definite, reads)
        _external_block(node.body, definite, reads)
        after_else = _external_block(node.orelse, definite, reads)
        return after_else if node.orelse and not _has_break(node) else definite
    if isinstance(node, ast.If):
        definite = _external(node.test, definite, reads)
        body_after = _external_block(node.body, definite, reads)
        else_after = _external_block(node.orelse, definite, reads) if node.orelse else definite
        return body_after & else_after
    if isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
        body_after = _external_block(node.body, definite, reads)
        handler_afters = []
        for h in node.handlers:
            if h.type is not None:
                _external(h.type, definite, reads)
            handler_afters.append(_external_block(h.body, definite | ({h.name} if h.name else set()), reads))
        success_after = _external_block(node.orelse, body_after, reads) if node.orelse else body_after
        after = success_after
        for handler_after in handler_afters:
            after = after & handler_after
        if node.finalbody:
            final_after = _external_block(node.finalbody, definite, reads)
            final_assigned = set(_assigned_in_block(node.finalbody))
            final_deleted = {t.id for n in ast.walk(ast.Module(body=node.finalbody, type_ignores=[]))
                             if isinstance(n, ast.Delete) for t in n.targets if isinstance(t, ast.Name)}
            after = (after - final_deleted) | (final_after & final_assigned)
        return after
    if isinstance(node, (ast.With, ast.AsyncWith)):
        for item in node.items:
            definite = _external(item.context_expr, definite, reads)
            if item.optional_vars is not None:
                _external_target(item.optional_vars, definite, reads)
                definite |= set(_target_names(item.optional_vars))
        return _external_block(node.body, definite, reads)
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        for d in node.decorator_list:
            definite = _external(d, definite, reads)
        for d in list(node.args.defaults) + [d for d in node.args.kw_defaults if d]:
            definite = _external(d, definite, reads)
        _external_block(node.body, definite | _fn_locals(node), reads)
        return definite | {node.name}
    if isinstance(node, ast.ClassDef):
        for d in node.decorator_list:
            definite = _external(d, definite, reads)
        for b in node.bases:
            definite = _external(b, definite, reads)
        for k in node.keywords:
            definite = _external(k.value, definite, reads)
        _external_block(node.body, definite | set(_assigned_in_block(node.body)), reads)
        return definite | {node.name}
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return definite | set(_assigned_in(node))
    if isinstance(node, ast.Delete):
        for t in node.targets:
            definite = _external(t, definite, reads)
        return definite
    if isinstance(node, ast.ExceptHandler):
        if node.type is not None:
            definite = _external(node.type, definite, reads)
        return _external_block(node.body, definite | ({node.name} if node.name else set()), reads)
    if type(node).__name__ == "Match":
        definite = _external(node.subject, definite, reads)
        for case in node.cases:
            bound = {n.name for n in ast.walk(case.pattern)
                     if type(n).__name__ in ("MatchAs", "MatchStar") and getattr(n, "name", None)}
            if case.guard is not None:
                _external(case.guard, definite | bound, reads)
            _external_block(case.body, definite | bound, reads)
        return definite
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, ast.expr_context):
            definite = _external(child, definite, reads)
    return definite


def _external_target(t, definite, reads):
    if isinstance(t, (ast.Tuple, ast.List)):
        for e in t.elts:
            _external_target(e, definite, reads)
    elif isinstance(t, ast.Starred):
        _external_target(t.value, definite, reads)
    elif isinstance(t, (ast.Subscript, ast.Attribute)):
        _external(t, definite, reads)


def _contains(node, target):
    return any(n is target for n in ast.walk(node))


def _definite_before(fn, loop):
    def search(stmts, definite):
        reads = []
        for stmt in stmts:
            if stmt is loop:
                return definite
            if _contains(stmt, loop):
                for h in getattr(stmt, "handlers", []):
                    if _contains(h, loop):
                        return search(h.body, definite | ({h.name} if h.name else set()))
                for case in getattr(stmt, "cases", []):
                    if _contains(case, loop):
                        return search(case.body, definite)
                entry = set(definite)
                if isinstance(stmt, (ast.With, ast.AsyncWith)):
                    for item in stmt.items:
                        if item.optional_vars is not None:
                            entry |= set(_target_names(item.optional_vars))
                if isinstance(stmt, (ast.For, ast.AsyncFor)):
                    entry |= set(_target_names(stmt.target))
                for field in ("body", "orelse", "finalbody"):
                    block = getattr(stmt, field, None)
                    if isinstance(block, list) and any(_contains(s, loop) for s in block):
                        return search(block, entry if field == "body" else definite)
                return definite
            definite = _external(stmt, definite, reads)
        return None

    found = search(fn.body, set(_param_names(fn)))
    return found if found is not None else set(_param_names(fn))


def _suffix_blocks(fn, loop):
    """Statement blocks that run after loop, innermost first, in execution order."""
    def search(stmts):
        for i, stmt in enumerate(stmts):
            if stmt is loop:
                return [stmts[i + 1:]]
            if not _contains(stmt, loop):
                continue
            rest = [stmts[i + 1:]]
            if isinstance(stmt, ast.Try) or type(stmt).__name__ == "TryStar":
                for field in ("body", "orelse", "finalbody"):
                    block = getattr(stmt, field)
                    if any(_contains(s, loop) for s in block):
                        inner = search(block)
                        if field == "body":
                            return inner + [stmt.orelse, stmt.finalbody] + rest
                        if field == "orelse":
                            return inner + [stmt.finalbody] + rest
                        return inner + rest
                for h in stmt.handlers:
                    if _contains(h, loop):
                        return search(h.body) + [stmt.finalbody] + rest
            for h in getattr(stmt, "handlers", []):
                if _contains(h, loop):
                    return search(h.body) + rest
            for case in getattr(stmt, "cases", []):
                if _contains(case, loop):
                    return search(case.body) + rest
            for field in ("body", "orelse", "finalbody"):
                block = getattr(stmt, field, None)
                if isinstance(block, list) and any(_contains(s, loop) for s in block):
                    return search(block) + rest
            return rest
        return []

    return search(fn.body)


def _closure_reads(fn, loop):
    closure = set()

    def visit(n, bound, in_closure):
        if n is loop:
            return
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.decorator_list:
                visit(d, bound, in_closure)
            for d in list(n.args.defaults) + [d for d in n.args.kw_defaults if d]:
                visit(d, bound, in_closure)
            for s in n.body:
                visit(s, bound | _fn_locals(n), True)
            return
        if isinstance(n, ast.ClassDef):
            for d in n.decorator_list:
                visit(d, bound, in_closure)
            for b in n.bases:
                visit(b, bound, in_closure)
            for s in n.body:
                visit(s, bound | set(_assigned_in_block(n.body)), True)
            return
        if isinstance(n, ast.Lambda):
            for d in list(n.args.defaults) + [d for d in n.args.kw_defaults if d]:
                visit(d, bound, in_closure)
            visit(n.body, bound | set(_param_names(n)), True)
            return
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            inner = set(bound)
            for g in n.generators:
                visit(g.iter, inner, in_closure)
                inner |= set(_target_names(g.target))
                for cond in g.ifs:
                    visit(cond, inner, in_closure)
            if isinstance(n, ast.DictComp):
                visit(n.key, inner, in_closure)
                visit(n.value, inner, in_closure)
            else:
                visit(n.elt, inner, in_closure)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in bound and in_closure:
            closure.add(n.id)
            return
        for c in ast.iter_child_nodes(n):
            visit(c, bound, in_closure)

    for s in fn.body:
        visit(s, set(), False)
    return closure


def _reads_after(fn, loop):
    reads = []
    definite = set()
    for block in _suffix_blocks(fn, loop):
        definite = _external_block(block, definite, reads)
    return set(reads) | _closure_reads(fn, loop)


def _exception_reads(fn, loop, assigned):
    """Names assigned in loop that a surrounding handler or finally block reads. If the loop
    raises, Python would see the partial assignments there, but an outlined call assigns its
    results only when it returns, so such a loop stays in Python."""
    found = set()

    def block_reads(stmts):
        return {n.id for s in stmts for n in ast.walk(s)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)} & set(assigned)

    def search(stmts, tries):
        for stmt in stmts:
            if stmt is loop:
                for node in tries:
                    for h in node.handlers:
                        found.update(block_reads(h.body))
                    found.update(block_reads(node.finalbody))
                return True
            if not _contains(stmt, loop):
                continue
            if isinstance(stmt, ast.Try) or type(stmt).__name__ == "TryStar":
                for field in ("body", "orelse"):
                    if any(_contains(s, loop) for s in getattr(stmt, field)):
                        return search(getattr(stmt, field), tries + [stmt])
                for h in stmt.handlers:
                    if _contains(h, loop):
                        return search(h.body, tries + [stmt])
                if any(_contains(s, loop) for s in stmt.finalbody):
                    return search(stmt.finalbody, tries)
            for h in getattr(stmt, "handlers", []):
                if _contains(h, loop):
                    return search(h.body, tries)
            for case in getattr(stmt, "cases", []):
                if _contains(case, loop):
                    return search(case.body, tries)
            for field in ("body", "orelse", "finalbody"):
                inner = getattr(stmt, field, None)
                if isinstance(inner, list) and any(_contains(s, loop) for s in inner):
                    return search(inner, tries)
            return False
        return False

    search(fn.body, [])
    return found

def _outermost_loops(fn):
    out = []

    def block(stmts):
        for stmt in stmts:
            if isinstance(stmt, (ast.For, ast.While)):
                out.append(stmt)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            else:
                for h in getattr(stmt, "handlers", []):
                    block(h.body)
                for case in getattr(stmt, "cases", []):
                    block(case.body)
                for field in ("body", "orelse", "finalbody"):
                    inner = getattr(stmt, field, None)
                    if isinstance(inner, list):
                        block(inner)

    block(fn.body)
    return out


def _loop_decline(loop, assigned, glob, nonloc):
    if set(assigned) & glob:
        return f"loop rebinds global {sorted(set(assigned) & glob)[0]}"
    if set(assigned) & nonloc:
        return f"loop rebinds nonlocal {sorted(set(assigned) & nonloc)[0]}"
    reasons = [(ast.Return, "loop returns from the function"),
               (ast.Yield, "loop yields"), (ast.YieldFrom, "loop yields"),
               (ast.Await, "loop awaits"), (ast.Global, "loop rebinds a global"),
               (ast.Nonlocal, "loop rebinds a nonlocal"),
               (ast.Import, "loop imports a module"), (ast.ImportFrom, "loop imports a module"),
               (ast.ClassDef, "loop defines a class"),
               (ast.FunctionDef, "loop defines a function"),
               (ast.AsyncFunctionDef, "loop defines a function"),
               (ast.AsyncFor, "loop is asynchronous"), (ast.AsyncWith, "loop is asynchronous"),
               (ast.Try, "loop contains try and except"), (ast.With, "loop contains a with block")]
    if hasattr(ast, "TryStar"):
        reasons.append((ast.TryStar, "loop contains try and except"))
    if hasattr(ast, "Match"):
        reasons.append((ast.Match, "loop contains a match block"))
    allowed = set()
    for n in ast.walk(loop):
        if isinstance(n, ast.Call):
            fname = n.func.id if isinstance(n.func, ast.Name) else None
            for a in n.args:
                if isinstance(a, ast.GeneratorExp) and fname in _IMMEDIATE:
                    allowed.add(id(a))
                if isinstance(a, ast.Lambda) and fname == "map":
                    allowed.add(id(a))
            for k in n.keywords:
                if isinstance(k.value, ast.Lambda) and k.arg == "key":
                    allowed.add(id(k.value))
    for n in ast.walk(loop):
        for kind, why in reasons:
            if isinstance(n, kind):
                return why
        if isinstance(n, ast.Delete) and any(isinstance(t, ast.Name) for t in n.targets):
            return "loop deletes a name"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) \
                and n.func.id in ("open", "eval", "exec", "__import__"):
            return f"loop calls {n.func.id}()"
        if isinstance(n, (ast.Lambda, ast.GeneratorExp)) and id(n) not in allowed:
            return "loop creates a lambda or generator that may escape the loop"
    stack = list(loop.orelse)
    while stack:
        n = stack.pop()
        if isinstance(n, (ast.Break, ast.Continue)):
            return "loop else clause crosses the loop boundary with break or continue"
        if isinstance(n, (ast.For, ast.AsyncFor, ast.While, ast.FunctionDef, ast.AsyncFunctionDef,
                          ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(n))
    return None


def _container_sig(sig):
    return sig.startswith(("list[", "dict[", "set[")) or \
        (sig.startswith("tuple[") and any(k in sig for k in ("list[", "dict[", "set[")))


def _nested_container_sig(sig):
    inner = sig[sig.find("[") + 1:] if "[" in sig else ""
    return any(k in inner for k in ("list[", "dict[", "set["))


def _root_name(node):
    while isinstance(node, (ast.Subscript, ast.Attribute)):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _mutates_given(loop, inputs, sig, defs):
    """Why this loop may change a container passed in from Python, or None. Native code works on
    a copy, so such a loop must stay in Python where the change is visible to the caller."""
    given = {name for name, s in zip(inputs, sig) if _container_sig(s)}
    if not given:
        return None
    aliases = set(given)
    changed = True
    while changed:
        changed = False
        for n in ast.walk(loop):
            pairs = []
            if isinstance(n, ast.Assign):
                pairs = [(t, n.value) for t in n.targets]
            elif isinstance(n, ast.AnnAssign) and n.value is not None:
                pairs = [(n.target, n.value)]
            for t, v in pairs:
                if isinstance(t, ast.Name) and isinstance(v, ast.Name) and v.id in aliases \
                        and t.id not in aliases:
                    aliases.add(t.id)
                    changed = True
    if any(_nested_container_sig(s) for name, s in zip(inputs, sig) if name in given):
        for n in ast.walk(loop):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) \
                    and n.func.attr in MUTATORS:
                return "loop may change a container nested inside a value it was given"
            targets = n.targets if isinstance(n, ast.Assign) else \
                [n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else \
                n.targets if isinstance(n, ast.Delete) else []
            if any(isinstance(t, (ast.Subscript, ast.Attribute)) for t in targets):
                return "loop may change a container nested inside a value it was given"
    for n in ast.walk(loop):
        if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id in aliases:
            return "loop changes a container it was given in place"
        targets = n.targets if isinstance(n, ast.Assign) else \
            [n.target] if isinstance(n, (ast.AugAssign, ast.AnnAssign)) else \
            n.targets if isinstance(n, ast.Delete) else []
        for t in targets:
            if isinstance(t, (ast.Subscript, ast.Attribute)) and _root_name(t) in aliases:
                return "loop changes a container it was given"
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Attribute) and _root_name(n.func.value) in aliases \
                    and n.func.attr not in _SAFE_METHODS:
                return "loop changes a container it was given"
            passed = [(i, a) for i, a in enumerate(n.args) if isinstance(a, ast.Name) and a.id in aliases]
            passed += [(k.arg, k.value) for k in n.keywords
                       if isinstance(k.value, ast.Name) and k.value.id in aliases]
            if passed and isinstance(n.func, ast.Name):
                callee = defs.get(n.func.id)
                if callee is None:
                    if n.func.id not in _SAFE_BUILTINS:
                        return "loop passes a container it was given to a function Flint cannot see"
                else:
                    for where, _a in passed:
                        if isinstance(where, int):
                            if where < len(callee.args.args) and mutates_params(
                                    callee, {callee.args.args[where].arg}, defs):
                                return "loop passes a container it was given to a function that changes it"
                        elif where in _param_names(callee) and mutates_params(callee, {where}, defs):
                            return "loop passes a container it was given to a function that changes it"
    return None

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

    def _make_function(self, funcdef, globals_dict, closure_name=None, closure_value=None):
        """Define funcdef in the real module globals without leaving its name behind, so global
        reads and writes behave exactly as they do in the original function."""
        make_name = "__flint_make__"
        while make_name in globals_dict:
            make_name += "_"
        args = ast.arguments(posonlyargs=[], args=[ast.arg(arg=closure_name)] if closure_name else [],
                             vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[])
        ret = ast.Return(value=ast.Name(id=funcdef.name, ctx=ast.Load()))
        ret.lineno = getattr(funcdef, "end_lineno", None) or getattr(funcdef, "lineno", 1)
        ret.col_offset = 0
        maker = ast.FunctionDef(name=make_name, args=args, body=[funcdef, ret],
                                decorator_list=[], returns=None)
        maker.lineno = 1
        maker.col_offset = 0
        maker.end_lineno = ret.lineno
        maker.end_col_offset = 0
        module = ast.fix_missing_locations(ast.Module(body=[maker], type_ignores=[]))
        exec(compile(module, "<flint outlined loop>", "exec"), globals_dict)
        make = globals_dict.pop(make_name)
        return make(closure_value) if closure_name else make()

    def _loop_dispatcher(self, friendly, synthetic_name, python_fn, inputs, outputs, loop):
        cache = {}
        hybrid = self
        plain = set()
        alias_source = {}
        for n in ast.walk(loop):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    plain |= set(_target_names(t))
                    if isinstance(t, ast.Name) and isinstance(n.value, (ast.Name, ast.Subscript, ast.Attribute)):
                        alias_source[t.id] = _root_name(n.value)
            elif isinstance(n, ast.AnnAssign):
                plain |= set(_target_names(n.target))
            elif isinstance(n, (ast.For, ast.AsyncFor)):
                plain |= set(_target_names(n.target))
            elif isinstance(n, ast.NamedExpr):
                plain.add(n.target.id)

        def call(*values):
            sig = tuple(type_sig(v) for v in values)
            if None in sig:
                bad = inputs[sig.index(None)]
                hybrid.report[(friendly, sig)] = \
                    f"python: loop input {bad} has no exact native form (outlined loop stays in Python)"
                return python_fn(*values)
            reason = _mutates_given(loop, inputs, sig, hybrid.defs)
            if reason is None:
                for out in outputs:
                    source = alias_source.get(out)
                    if source in inputs and _container_sig(sig[inputs.index(source)]):
                        reason = "loop returns a container it was given under another name"
                        break
            if reason is not None:
                hybrid.report[(friendly, sig)] = f"python: {reason} (outlined loop stays in Python)"
                return python_fn(*values)
            impl = cache.get(sig, False)
            if impl:
                deps = hybrid.deps.get((synthetic_name, sig))
                if deps and any(hybrid.globals.get(n, deps) is not v for n, v in deps):
                    impl = False
            if impl is False:
                impl = cache[sig] = hybrid.compile(synthetic_name, sig)
                how = hybrid.report.pop((synthetic_name, sig), None)
                if how is not None:
                    how = how.replace(synthetic_name + "()", friendly)
                    if how == "native":
                        how = "native (outlined loop)"
                    elif how.startswith("python:"):
                        how += " (outlined loop stays in Python)"
                    hybrid.report[(friendly, sig)] = how
            if impl is None:
                return python_fn(*values)
            try:
                result = impl(*values)
            except RuntimeError as e:
                if not str(e).startswith("__flint_fallback__"):
                    raise
                hybrid.replay_stdin()
                why = str(e).partition(": ")[2] or "unknown"
                hybrid.report[(friendly, sig)] = \
                    f"native, but a call fell back to python ({why}) (outlined loop)"
                return python_fn(*values)
            if outputs:
                vals = list(result) if len(outputs) > 1 else [result]
                changed = False
                for j, out in enumerate(outputs):
                    if out in inputs and out not in plain \
                            and _container_sig(sig[inputs.index(out)]):
                        # Native code copied this container and the loop never rebound the name,
                        # so the caller keeps the very object Python would have kept.
                        vals[j] = values[inputs.index(out)]
                        changed = True
                if changed:
                    result = tuple(vals) if len(outputs) > 1 else vals[0]
            return result

        return call

    def build_outlined(self, name, fn):
        """The original function with each outlinable outermost loop replaced by a call to its
        synthetic function, or None when no loop can be outlined safely."""
        node = self.defs.get(name)
        if node is None or getattr(fn, "__closure__", None):
            return None
        locals_set = _fn_locals(node)
        for n in ast.walk(node):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) \
                    and n.func.id in ("locals", "vars", "eval", "exec", "globals", "dir") \
                    and n.func.id not in locals_set:
                return None
        glob, nonloc = _declared(node)
        globals_dict = self.globals if self.globals is not None else fn.__globals__
        candidates = []
        for loop in _outermost_loops(node):
            friendly = f"{name} loop at line {loop.lineno}"
            assigned = _assigned_in(loop)
            reads = []
            _external(loop, set(), reads)
            inputs = [r for r in reads if r in locals_set]
            later = _reads_after(node, loop)
            outputs = [a for a in assigned if a in later]
            definite = _definite_before(node, loop)
            reason = _loop_decline(loop, assigned, glob, nonloc)
            if reason is None and _exception_reads(node, loop, assigned):
                bad = sorted(_exception_reads(node, loop, assigned))[0]
                reason = f"loop is inside try and a handler or finally block reads {bad}"
            if reason is None:
                missing = [i for i in inputs if i not in definite]
                if missing:
                    reason = f"loop reads {missing[0]} before it is definitely assigned"
            if reason is None:
                definite_out = set()
                if loop.orelse and not _has_break(loop):
                    definite_out = _external_block(loop.orelse, set(), []) & set(outputs)
                for out in outputs:
                    if out not in inputs and out in definite:
                        inputs.append(out)
                    elif out not in inputs and out not in definite_out:
                        reason = f"loop may leave {out} unassigned on some path"
                        break
            if reason is not None:
                self.report[(friendly, ())] = f"python: {reason} (loop not outlined)"
                continue
            synthetic_name = f"__flint_{name}_loop_{loop.lineno}_{loop.col_offset}"
            while synthetic_name in self.defs:
                synthetic_name += "_"
            if outputs:
                ret = ast.Tuple(elts=[ast.Name(id=o, ctx=ast.Load()) for o in outputs], ctx=ast.Load()) \
                    if len(outputs) > 1 else ast.Name(id=outputs[0], ctx=ast.Load())
                ret.lineno = loop.end_lineno
                ret.col_offset = loop.col_offset
                ret.end_lineno = loop.end_lineno
                ret.end_col_offset = loop.end_col_offset
                for elt in getattr(ret, "elts", []):
                    elt.lineno = loop.end_lineno
                    elt.col_offset = loop.col_offset
                    elt.end_lineno = loop.end_lineno
                    elt.end_col_offset = loop.end_col_offset
                return_stmt = ast.Return(value=ret)
                return_stmt.lineno = loop.end_lineno
                return_stmt.col_offset = loop.col_offset
                return_stmt.end_lineno = loop.end_lineno
                return_stmt.end_col_offset = loop.end_col_offset
                body = [copy.deepcopy(loop), return_stmt]
            else:
                body = [copy.deepcopy(loop)]
            synthetic = ast.FunctionDef(
                name=synthetic_name,
                args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=i) for i in inputs], vararg=None,
                                   kwonlyargs=[], kw_defaults=[], kwarg=None, defaults=[]),
                body=body, decorator_list=[], returns=None)
            synthetic.lineno = loop.lineno
            synthetic.col_offset = loop.col_offset
            synthetic.end_lineno = loop.end_lineno
            synthetic.end_col_offset = loop.end_col_offset
            for arg in synthetic.args.args:
                arg.lineno = loop.lineno
                arg.col_offset = loop.col_offset
                arg.end_lineno = loop.lineno
                arg.end_col_offset = loop.col_offset
            self.defs[synthetic_name] = synthetic
            python_fn = self._make_function(copy.deepcopy(synthetic), globals_dict)
            dispatcher = self._loop_dispatcher(friendly, synthetic_name, python_fn, inputs, outputs, loop)
            candidates.append((loop, inputs, outputs, dispatcher))
        if not candidates:
            return None
        loops_name = "__flint_loops__"
        all_names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | locals_set
        while loops_name in all_names or loops_name in globals_dict:
            loops_name += "_"
        by_pos = {(loop.lineno, loop.col_offset, loop.end_lineno, loop.end_col_offset): (i, inputs, outputs)
                  for i, (loop, inputs, outputs, _d) in enumerate(candidates)}

        def block(stmts):
            out = []
            for stmt in stmts:
                key = (stmt.lineno, stmt.col_offset, stmt.end_lineno, stmt.end_col_offset)
                if key in by_pos:
                    i, inputs, outputs = by_pos[key]
                    call = f"{loops_name}[{i}]({', '.join(inputs)})"
                    if len(outputs) > 1:
                        src = f"{', '.join(outputs)} = {call}"
                    elif outputs:
                        src = f"{outputs[0]} = {call}"
                    else:
                        src = call
                    replacement = ast.parse(src).body[0]
                    for n in ast.walk(replacement):
                        n.lineno = stmt.lineno
                        n.col_offset = stmt.col_offset
                        n.end_lineno = stmt.lineno
                        n.end_col_offset = stmt.end_col_offset
                    out.append(replacement)
                    continue
                if isinstance(stmt, (ast.For, ast.While, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    out.append(stmt)
                    continue
                for h in getattr(stmt, "handlers", []):
                    h.body = block(h.body)
                for case in getattr(stmt, "cases", []):
                    case.body = block(case.body)
                for field in ("body", "orelse", "finalbody"):
                    inner = getattr(stmt, field, None)
                    if isinstance(inner, list):
                        setattr(stmt, field, block(inner))
                out.append(stmt)
            return out

        transformed = copy.deepcopy(node)
        transformed.decorator_list = []
        transformed.returns = None
        for arg in list(getattr(transformed.args, "posonlyargs", [])) + list(transformed.args.args) \
                + list(transformed.args.kwonlyargs) \
                + [a for a in (transformed.args.vararg, transformed.args.kwarg) if a]:
            arg.annotation = None
        transformed.args.defaults = []
        transformed.args.kw_defaults = [None] * len(transformed.args.kwonlyargs)
        transformed.body = block(transformed.body)
        result = self._make_function(transformed, globals_dict, loops_name,
                                     tuple(d for _l, _i, _o, d in candidates))
        result.__defaults__ = fn.__defaults__
        result.__kwdefaults__ = fn.__kwdefaults__
        result.__annotations__ = dict(getattr(fn, "__annotations__", {}))
        result.__name__ = fn.__name__
        result.__qualname__ = fn.__qualname__
        result.__doc__ = fn.__doc__
        return result

    def wrap(self, fn, name):
        cache = {}
        outlined = [False]
        hybrid = self

        def run_outlined(*args, **kw):
            # Whole function compilation was tried first and declined, or could not be tried for
            # these arguments. The outlined form keeps this function in Python and compiles each
            # outermost loop that can compile on its own.
            if outlined[0] is False:
                try:
                    outlined[0] = hybrid.build_outlined(name, fn)
                except Exception as e:  # noqa: BLE001 - a backend failure must not break the program
                    warn_once(f"flint: internal error outlining loops in {name}(); it runs in Python "
                              f"(please report it: https://github.com/okarin1511/flintlang/issues)\n"
                              f"  {str(e).splitlines()[0]}")
                    outlined[0] = None
            return (outlined[0] or fn)(*args, **kw)

        def call(*args, **kw):
            if kw:
                return run_outlined(*args, **kw)
            sig = tuple(type_sig(a) for a in args)
            if None in sig:
                return run_outlined(*args)
            impl = cache.get(sig, False)
            if impl:
                deps = hybrid.deps.get((name, sig))
                if deps and any(hybrid.globals.get(n, deps) is not v for n, v in deps):
                    impl = False  # a global it inlined was rebound: compile again for the new value
            if impl is False:
                impl = cache[sig] = hybrid.compile(name, sig)
            if impl is None:
                return run_outlined(*args)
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
                sys.stderr.write(f"flint: {name}({', '.join(sig)}) -> {how}\n")


if __name__ == "__main__":
    main(sys.argv[1:])
