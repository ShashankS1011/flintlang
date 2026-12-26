# flint: native
# Counter and defaultdict print as Python prints them (a Counter most common first).
from collections import Counter, defaultdict

c = Counter("abracadabra")
print(c, Counter(), Counter([3, 1, 3, 2, 1, 3]))
c["z"] += 0
print(c, str(c), f"{c}", [c], c.most_common(2))
c.clear()
print(c)
dd = defaultdict(int)
dd["x"] += 2
print(dd, defaultdict(list), repr(dd))
dl = defaultdict(list)
dl["k"].append(1.5)
print(dl, dl.copy())
ds = defaultdict(set)
ds[1].add(2)
print(ds, {"plain": 1})
