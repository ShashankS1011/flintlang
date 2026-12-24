# Same output under CPython and Flint (hybrid): globals inlined into native code, and rebound later.
WORDS = ("a", "b", "a", "c")
LIMIT = 10
TABLE = {"x": 1}


class Unused:
    pass


def count(x):
    n = 0
    for w in WORDS:
        if w == x:
            n += 1
    return n


def below(xs):
    n = 0
    for v in xs:
        if v < LIMIT:
            n += 1
    return n


def look(k):
    t = 0
    for i in range(3):
        t += TABLE[k]
    return t


xs = list(range(30))
print(count("a"), count("c"), below(xs), look("x"))
LIMIT = 20
WORDS = ("c", "c")
TABLE["x"] = 5
print(count("a"), count("c"), below(xs), look("x"))
