# flint: native
# A list built from range() (or by sorted/reversed/list of an iteration) that later holds floats too.
xs = list(range(3))
xs.append(0.5)
print(xs, sum(xs))
ys = list(range(3, 7, 2)) + [x for x in [3.0, 7.75] if x > 5]
print(ys)
zs = sorted(range(4), key=lambda v: -v)
zs[0] = 2.5
print(zs)
ws = list(reversed(range(3)))
ws.append(1.5)
print(ws, max(ws))
