# Same output under CPython and Flint: radix sort must match Python's sort exactly.
# flint: native
seed = 7
xs = []
for i in range(50000):
    seed = (seed * 1103515245 + 12345) % 2147483648
    hi = seed
    seed = (seed * 1103515245 + 12345) % 2147483648
    xs.append((hi - 1073741824) * 2147483648 + seed)
xs.append(0)
xs.append(-1)
xs.sort()
ok = True
for i in range(1, len(xs)):
    if xs[i - 1] > xs[i]:
        ok = False
print(ok, xs[0], xs[-1], len(xs), sum(x % 1000 for x in xs))
zs = [(i * 7919) % 11 - 5 for i in range(10000)]
zs.sort(reverse=True)
print(zs[0], zs[-1], zs[5000])
