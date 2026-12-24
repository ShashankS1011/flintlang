# Same output under CPython and Flint: sum() of floats with CPython's compensated summation (3.12+).
# flint: native
xs = [0.1] * 10 + [1e100, 1.0, -1e100] + [0.3, 0.7e-16, 2.5]
print(sum(xs), sum(x for x in xs), sum(xs, 0.5), sum([1e16, 1.0, 1.0, -1e16]), sum([-0.0, -0.0]), sum([-0.0], -0.0))
ys = []
seed = 5
for i in range(1000):
    seed = (seed * 1103515245 + 12345) % 2147483648
    ys.append(seed / 977.0 - 1000.0)
print(sum(ys), sum(y * 1e-3 for y in ys), sum(ys[::7], 1.5), sum([1, 2, 3], 0.25), sum(v * 2 for v in [1, 2]))
print(sum([float("inf"), 1.0]), sum([1e308, 1e308]), sum([3, 4]), sum(range(10), 7))
