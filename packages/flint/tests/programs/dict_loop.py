# Same output under CPython and Flint: changing a dict's values while looping is fine (its size may not change).
# flint: native
d = {i: i * i for i in range(20)}
for k in d:
    d[k] = d[k] + 1
for k, v in d.items():
    d[k] = v * 2
for v in d.values():
    print(v, end=" ")
print()
del d[3]
d[3] = 0
print(list(d.items())[-3:])
