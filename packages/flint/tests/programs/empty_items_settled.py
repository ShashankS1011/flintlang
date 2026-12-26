# flint: native
# Items of containers that never get one (sum([]), for w in []) are ints, and what is computed from
# them has its own type: sum([]) ** 0.5 is a float, round() of a float with digits stays a float.
n = 4
print(n)
n += round((abs(sum([])) % 10) ** 0.5, 1)
print(n, [n, 1, 2.0])
print(round(round(2 / 3, 2), 1), min(0.5 + sum([]), max(7, 1 // 5)), sep="")
m = sum(sorted([]))
m *= sum([-1.25, -0.0])
print("m", m)
f = abs(-sum([]))
print([f], (list(reversed([f])) + [f])[::-2], f % 1000)
