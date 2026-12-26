# flint: native
# Lists, dicts, sets and tuples holding ints and floats together keep each element's own type.
xs = [1, 2.5, 3, 0.0, -2]
print(xs, len(xs), xs[0], xs[1], xs[-1])
xs.append(7)
xs.append(7.0)
xs[0] = 1.25
print(xs, 7 in xs, 7.5 in xs, xs.index(7.0), xs.count(7))
print(sorted(xs), sorted(xs, reverse=True), min(xs), max(xs), sum(xs))
ys = [0] * 4
ys[2] = 0.5
print(ys, sum(ys))
ints = [1, 2, 3]
total = ints[0]
total += 0.5
print(ints, total)
d = {}
for w in ["a", "b", "a", "c", "a"]:
    d[w] = d.get(w, 0) + 1
d["b"] = 2.5
print(d, d["a"], d.get("z", 0), d.get("a", 0.0))
e = {"x": 0}
e["x"] += 0.1
e["y"] = 3
print(e, list(e.values()), sum(e.values()))
s = {1, 2.0, 3}
s.add(1.0)
s.add(4)
print(sorted(s), len(s), 2 in s, 2.5 in s)
keys = {}
keys[1] = "int"
keys[1.0] = "float key, same slot"
keys[2.5] = "x"
print(keys)
pairs = [(1, "a"), (0.5, "b"), (1.0, "c")]
pairs.sort()
print(pairs)
for v in (1, 2.5, True):
    print(v, v * 2)
m = [[1, 2], [3.5, 4]]
print(m)
