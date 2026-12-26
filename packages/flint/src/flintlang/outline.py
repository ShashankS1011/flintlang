"""Loop outlining for hybrid mode: hot loops of a function that cannot compile as a whole.

For such a function, each outermost `for`/`while` loop that can be moved out without changing what the
program does becomes a synthetic top-level function, `__flint_<fn>_L<line>(inputs) -> outputs`, and the
loop is replaced by a call that rebinds the outputs. The synthetic functions then go through hybrid mode
like any other function: compiled for the argument types they get, or run in CPython.

A loop qualifies only when the move is exact (see `Outliner.qualifies`): no return/yield/global/del
inside, not inside a `try`, every input bound when the loop starts, and every output bound before the
loop too (so a loop that runs zero times leaves it as Python would). Containers it mutates are caught
later by hybrid's mutation check, which keeps such a loop in CPython.
"""
import ast

FORBIDDEN = (ast.Return, ast.Yield, ast.YieldFrom, ast.Await, ast.Global, ast.Nonlocal, ast.Delete, ast.NamedExpr,
             ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.Try, ast.With, ast.Import,
             ast.ImportFrom)
if hasattr(ast, "TryStar"):
    FORBIDDEN = FORBIDDEN + (ast.TryStar,)
DYNAMIC = {"locals", "vars", "exec", "eval", "globals", "dir", "super"}


def stored(node):
    """Names a statement or expression binds in the current scope (not inside comprehensions)."""
    out = set()

    def walk(n):
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            for g in n.generators:
                walk(g.iter)
            return
        if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        for c in ast.iter_child_nodes(n):
            walk(c)
    walk(node)
    return out


def loaded(node):
    """Names a statement or expression reads (comprehension variables count, conservatively)."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def targets(t):
    return {n.id for n in ast.walk(t) if isinstance(n, ast.Name)}


def definitely_assigned(stmts, bound):
    """Names certainly bound after running `stmts`, given those bound before."""
    bound = set(bound)
    for s in stmts:
        if isinstance(s, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            if not isinstance(s, ast.AnnAssign) or s.value is not None:
                for t in (s.targets if isinstance(s, ast.Assign) else [s.target]):
                    bound |= targets(t) if isinstance(t, (ast.Name, ast.Tuple, ast.List)) else set()
        elif isinstance(s, ast.If):
            bound |= definitely_assigned(s.body, bound) & definitely_assigned(s.orelse, bound)
        elif isinstance(s, ast.With):
            for item in s.items:
                if item.optional_vars is not None:
                    bound |= targets(item.optional_vars)
            bound = definitely_assigned(s.body, bound)
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            bound |= {(a.asname or a.name).split(".")[0] for a in s.names}
        elif isinstance(s, (ast.FunctionDef, ast.ClassDef)):
            bound.add(s.name)
        elif isinstance(s, ast.Try):
            # Reaching the end: the body (then else) ran to completion, or a handler did.
            done = definitely_assigned(s.body + s.orelse, bound)
            for h in s.handlers:
                done &= definitely_assigned(h.body, bound | ({h.name} if h.name else set())) - {h.name}
            bound = definitely_assigned(s.finalbody, done)
        elif isinstance(s, (ast.Return, ast.Raise, ast.Break, ast.Continue)):
            break
        # loops (may run zero times) and try (may stop anywhere) bind nothing for certain
    return bound


def maybe_read(stmts, names, bound=frozenset()):
    """Which of `names` running `stmts` may read before certainly assigning them."""
    found, bound = set(), set(bound)
    for s in stmts:
        if isinstance(s, ast.If):
            found |= (loaded(s.test) & names) - bound
            found |= maybe_read(s.body, names, bound) | maybe_read(s.orelse, names, bound)
        elif isinstance(s, (ast.For, ast.AsyncFor)):
            found |= (loaded(s.iter) & names) - bound
            found |= maybe_read(s.body, names, bound | targets(s.target)) | maybe_read(s.orelse, names, bound)
        elif isinstance(s, ast.While):
            found |= (loaded(s.test) & names) - bound
            found |= maybe_read(s.body, names, bound) | maybe_read(s.orelse, names, bound)
        else:
            reads = loaded(s)
            if isinstance(s, ast.AugAssign):
                reads |= targets(s.target)
            found |= (reads & names) - bound
        bound = definitely_assigned([s], bound)
        if isinstance(s, (ast.Return, ast.Raise)):
            break
    return found


class Outliner:
    def __init__(self, fn):
        self.fn = fn
        args = fn.args
        self.params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
        self.params |= {a.arg for a in (args.vararg, args.kwarg) if a is not None}
        self.locals = self.params | stored(fn)
        for n in ast.walk(fn):
            if isinstance(n, (ast.Global, ast.Nonlocal)):
                self.locals -= set(n.names)
        self.declared = {name for n in ast.walk(fn) if isinstance(n, (ast.Global, ast.Nonlocal)) for name in n.names}
        self.dynamic = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in DYNAMIC
                           for n in ast.walk(fn))
        self.loops = []  # (synthetic FunctionDef, call statement, loop node)

    def run(self):
        """Rewrites self.fn in place; returns the synthetic functions to add to the module."""
        if not self.dynamic:
            self.block(self.fn.body, set(self.params), [])
        return self.loops

    def block(self, stmts, bound, after):
        """Outlines loops in `stmts`; `after` is what may run later (statement lists), for liveness."""
        for i, s in enumerate(stmts):
            rest = [stmts[i + 1:]] + after
            if isinstance(s, (ast.For, ast.While)):
                call = self.outline(s, bound, rest)
                if call is not None:
                    stmts[i] = call
                else:
                    inner_after = [[s]] + rest  # the next iteration runs after the body
                    body_bound = bound | (targets(s.target) if isinstance(s, ast.For) else set())
                    self.block(s.body, body_bound, inner_after)
            elif isinstance(s, ast.If):
                self.block(s.body, bound, rest)
                self.block(s.orelse, bound, rest)
            bound = definitely_assigned([s], bound)

    def qualifies(self, loop, bound, after):
        """(inputs, outputs) if moving `loop` into its own function changes nothing, else None."""
        for n in ast.walk(loop):
            if isinstance(n, FORBIDDEN):
                return None
        assigned = stored(loop) & self.locals
        if assigned & self.declared:
            return None
        inputs = maybe_read([loop], self.locals) | (loaded(loop) & self.locals - assigned)
        inputs &= self.locals
        if not inputs <= bound:
            return None
        live = set()
        for stmts in after:
            live |= maybe_read(stmts, assigned)
        outputs = assigned & live
        if not outputs <= bound:
            return None
        return sorted(inputs), sorted(outputs)

    def outline(self, loop, bound, after):
        q = self.qualifies(loop, bound, after)
        if q is None:
            return None
        inputs, outputs = q
        name = f"__flint_{self.fn.name}_L{loop.lineno}"
        body = [loop]
        if outputs:
            ret = ast.Return(value=ast.Tuple(elts=[ast.Name(id=o, ctx=ast.Load()) for o in outputs], ctx=ast.Load()))
            body.append(ast.copy_location(ret, loop))
        extra = {"type_params": []} if "type_params" in ast.FunctionDef._fields else {}
        fn = ast.FunctionDef(name=name, args=ast.arguments(posonlyargs=[], args=[ast.arg(arg=a) for a in inputs],
                                                           vararg=None, kwonlyargs=[], kw_defaults=[], kwarg=None,
                                                           defaults=[]),
                             body=body, decorator_list=[], returns=None, **extra)
        ast.copy_location(fn, loop)
        call = ast.Call(func=ast.Name(id=name, ctx=ast.Load()), args=[ast.Name(id=a, ctx=ast.Load()) for a in inputs],
                        keywords=[])
        if outputs:
            target = ast.Tuple(elts=[ast.Name(id=o, ctx=ast.Store()) for o in outputs], ctx=ast.Store())
            stmt = ast.Assign(targets=[target], value=call)
        else:
            stmt = ast.Expr(value=call)
        ast.copy_location(stmt, loop)
        ast.fix_missing_locations(fn)
        ast.fix_missing_locations(stmt)
        self.loops.append((fn, stmt, loop))
        return stmt


def outline(fn):
    """Rewrites FunctionDef `fn` in place; returns [(synthetic FunctionDef, loop line)]."""
    return [(f, loop.lineno) for f, _, loop in Outliner(fn).run()]
