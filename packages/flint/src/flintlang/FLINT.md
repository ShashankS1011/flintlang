# Flint

Flint is Python syntax compiled to native code. Write ordinary, idiomatic Python 3; it runs at C speed.

**Plain code is the fast code.** Loops, indexing, `dict`, `list` and string methods compile to tight
native code. Do not micro-optimise: no `bytearray` tricks, no slice-assignment sieves, no
`sys.stdin.buffer`, no binding methods to locals. Write the simplest correct program.

## Rules that differ from Python
- Every variable, list element and dict value has one type, inferred from use. `x = 0` then
  `x = "a"` is an error. Numbers mix as in Python: `x = 0` then `x += 0.5` is the int 0 before
  and a float after, and `[1, 2.5]` keeps both as they are.
- `int` is 64-bit in native code; past that, `flint run` reruns the program in CPython before any output is seen (a standalone binary stops with an error). Sets iterate in the same order as CPython's. `str` is ASCII text in native code: non-ASCII literals keep a function in CPython, and non-ASCII input makes `flint run` rerun the program in CPython.
- An empty `[]`, `{}` or `set()` gets its type from later use; annotate if it is never filled: `xs: list[int] = []`.
- Functions are top-level `def`s. Parameter types are inferred from the calls.

## Available
- Statements: `def`, `return`, `if/elif/else`, `for`/`while` (with `else`), `break`, `continue`,
  assignment and unpacking (`a, b = b, a`), `+=` etc., `del d[k]`, `assert`, `global`,
  `with open(path) as f:` (`read`, `readline`, `readlines`, `write`, iterate lines; modes `r`, `w`, `a`).
- Types: `int`, `float`, `bool`, `str`, `list`, `dict`, `set`, `tuple`, `collections.deque`,
  `collections.defaultdict` (factory `int`/`float`/`str`/`list`/`set`), `collections.Counter`.
- Expressions: arithmetic (`//` and `%` follow Python), comparisons (chained), `and/or/not`,
  `x if c else y`, `in`, indexing, slicing, list/set/dict comprehensions, generator expressions,
  f-strings with format specs, `%` formatting, `str.format`, `lambda` as `key=` or in `map()`.
- Builtins: `print` (`sep`, `end`), `input`, `len`, `range`, `enumerate`, `zip`, `reversed`, `sorted`
  (`key`, `reverse`), `min`, `max`, `sum`, `any`, `all`, `abs`, `map`, `int`, `float`, `str`, `bool`,
  `ord`, `chr`, `divmod`, `pow`, `round`, `iter`, `next`, `list`, `set`, `dict`.
- Methods: list `append pop extend insert sort reverse index count remove copy clear`;
  str `split rsplit strip lstrip rstrip lower upper casefold capitalize title swapcase replace join
  startswith endswith removeprefix removesuffix find rfind index rindex count partition rpartition
  ljust rjust center zfill expandtabs splitlines isalpha isdigit isalnum isspace islower isupper
  istitle isnumeric isdecimal isascii isidentifier isprintable`; dict `get(k, default) items keys
  values setdefault pop update most_common`; set `add discard remove pop update union intersection difference symmetric_difference issubset
  issuperset isdisjoint` and their `_update` forms, operators `| & - ^` (and `|=` ...) and `< <= > >=`; deque `append
  appendleft popleft pop`.
- Modules: `sys` (`sys.argv`, `sys.stdin.read()`, `sys.stdin.readline()`, `for line in sys.stdin`,
  `sys.stdout.write`, `sys.exit`), `math`, `heapq`, `bisect`, `collections`, `string`. heapq keeps the same list layout as CPython's.

## Not available
Classes, exceptions (`try`), generators (`yield`), nested functions, passing functions as
values, `*args`/`**kwargs`, `None` values (`return` with no value is fine), arbitrary-precision ints.

## Python libraries
Any other import (`numpy`, `pandas`, `re`, `json`, ...) runs through CPython. Its values are Python
objects: call them normally, and convert results to Flint values with `int()`, `float()` or `str()`.
