# flint: native
# Reading a missing key: a Counter gives 0 without storing it, a defaultdict stores a new default,
# and d[k] += v on a Counter or defaultdict starts from that default.
from collections import Counter, defaultdict

c = Counter("abracadabra")
print(c["z"], len(c), c["a"], "z" in c)
c["q"] += 2
print(len(c), c["q"], c.copy()["nope"], len(c))
dd = defaultdict(int)
dd["x"] += 1
print(dd["y"], len(dd), sorted(dd))
dl = defaultdict(list)
dl["a"].append(1)
print(len(dl["b"]), len(dl), dl["a"])
ds = defaultdict(set)
ds[3].add(4)
print(ds[3], len(ds[9]), len(ds))
d = {"a": 1}
d["a"] += 5
print(d["a"], d.get("zz", 7), len(d))
e = Counter()
e.clear()
print(e["k"], len(e))
