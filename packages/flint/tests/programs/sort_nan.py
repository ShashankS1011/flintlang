# Sorting floats that include a NaN: where a NaN ends up depends on timsort's exact steps, so the
# program reruns in CPython and prints Python's order.
nan = float("nan")
xs = [3.0, nan, 1.0, 0.0, 2.0, nan, 0.5, -0.0, 7.0, 1.0]
print(sorted(xs), sorted(xs, reverse=True), max(xs), min(xs))
ys = [(0.0, 1), (nan, 2), (1.0, 3)] * 4
print(sorted(ys), sorted([5.0, nan, 2.0], key=lambda v: -v))
