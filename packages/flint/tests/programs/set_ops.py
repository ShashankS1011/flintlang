# Same output under CPython and Flint: set operators and methods, including the order Python iterates the results in.
# flint: native
a = {1, 2, 3}
b = {2, 3, 4}
print(a | b, a & b, a - b, b - a, a ^ b, b ^ a)
print(a.union(b), a.intersection(b), a.difference(b), a.symmetric_difference(b))
print(a.issubset(b), {2, 3}.issubset(b), b.issuperset({2}), a.isdisjoint({7, 8}), a.isdisjoint(b))
s = {3, 1, 2, 100, 9, 17, 33, 1000003, -5, 64}
print(s)
for x in s:
    print(x, end=" ")
print()
t = set()
for i in range(40):
    t.add(i * 37 % 101)
    t.add(i * 1024)
print(t)
t.discard(0)
print(sorted(t)[:3], len(t), list(t)[:10])
print(a == {3, 2, 1}, a < a | b, a <= a, b > {2}, a != b)
e: set[int] = set()
print(e | a, e & a, a - e, e ^ e, a.union(), a.union([9, 8], {7}), a.intersection([3, 1, 99]), a.difference([1], {2}))
xs = {1, 2}
xs |= {5, 6}
xs &= {1, 5, 7}
xs -= {5}
xs ^= {9, 1}
print(xs)
words = {"b", "a"}
print(sorted(words | {"c"}), sorted(words & {"a"}), len(words ^ {"a", "z"}))
f = {1.5, 2.0, -0.5, 1e10}
print(f, {(1, 2), (3, 4), (0, 0)}, {True, False})
print(set([5, 4, 3, 2, 1, 5]), set(range(20, 0, -3)), {v * 9 for v in range(30)})
d = {k: 1 for k in [50, 10, 90, 30, 70, 20]}
print(set(d), set(d.keys()), set(s))
while t:
    t.pop()
    if len(t) % 10 == 0:
        print(len(t), t)
u = {1, 2, 3}
u.update([10, 20], {30})
u.intersection_update({1, 10, 30, 40})
u.difference_update([30])
u.symmetric_difference_update([1, 2])
print(u, u.copy())
print({-1, -2, 1, 2, 0}, {-2, -1, 7, 15, 23, 31}, {1000, 8, 16, 24, 32, 3, 11}, {(1, 2), (2, 1), (0, 5)}, {64, 0, 128, 8, 72})
print({0.5, 1.5, -7.25, 1e100}, {10 ** 9 + 7, 2 ** 40, -3, 9, 17, 25, 33, 41})
