# Same output under CPython and Flint: dense int keys, a jump to sparse keys, deletes, order.
# flint: native
d = {}
for i in range(1000):
    d[i] = i * i
del d[5]
d[10 ** 12] = 1
d[-3] = 2
d[5] = 99
print(len(d), d[999], d[10 ** 12], d[-3], 5 in d, 6 in d, 1001 in d)
print(list(d.keys())[:3], list(d.keys())[-3:], sum(d.values()))
e = {}
for i in range(50):
    e[(i * 37) % 50] = i
del e[0]
print(list(e.items())[:5], len(e), e.get(0, -1), e.get(37, -1))
