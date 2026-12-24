# Keyword arguments Flint does not implement are never ignored: this runs in CPython (hybrid) and matches.
s = "a b  c d"
print(s.split(maxsplit=1), s.split(None, 2), s.split(" ", maxsplit=2), s.rsplit(maxsplit=1))
print(sum([1, 2, 3], start=10), round(2.675, ndigits=2), int("ff", base=16), pow(3, 4, mod=5))
print("a\nb\n".splitlines(keepends=True))
xs = [3, 1, 2]
print(max(xs, default=0), max([], default=-1), min(4, 2, key=lambda v: -v))
print(next(iter([]), "none"), list(map(lambda a, b: a + b, [1, 2], [10, 20])))
print(list(zip([1, 2], [3, 4], strict=True)))
from collections import deque
print(deque([1, 2, 3, 4], maxlen=2), deque([1, 2, 3], 2))
with open("/dev/null", "w") as f:
    print("hidden", file=f)
print(str(b"xy", "ascii"))
