# A function compiled in hybrid mode hands a Counter or defaultdict back to Python as one.
from collections import Counter, defaultdict


class Tag:
    pass


def count(words):
    c = Counter()
    for w in words:
        c[w] += 1
    return c


def group(words):
    g = defaultdict(list)
    for w in words:
        g[len(w)].append(w)
    return g


ws = "the cat and the hat and the bat".split()
c = count(ws)
g = group(ws)
print(c, type(c).__name__, c["missing"], len(c))
print(g, type(g).__name__, g[9], len(g), Tag.__name__)
