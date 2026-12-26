# flint: native
# 0.0 and -0.0 are equal, so sorting keeps their order (Python's sort is stable), also in long
# lists and inside tuples.
xs = []
for i in range(3000):
    xs.append(0.0 if i % 3 else -0.0)
ys = sorted(xs)
print(ys[:9], ys[-5:])
xs.sort(reverse=True)
print(xs[:9])
pairs = [(0.0, "a"), (-0.0, "a"), (1.5, "b"), (0.0, "a")]
print(sorted(pairs), sorted(pairs, reverse=True), sorted([0.0, -1.5, -0.0, 2.0]))
