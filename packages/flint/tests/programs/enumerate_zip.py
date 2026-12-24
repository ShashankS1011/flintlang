# Same output under CPython and Flint: enumerate over zip, slices of split input, nested unpacking.
# flint: native
import sys

d = sys.stdin.buffer.read().split()
n = int(d[0])
a = sorted(map(int, d[1:2 * n + 1:2]))
b = sorted(map(int, d[2:2 * n + 2:2]))
for i, (x, y) in enumerate(zip(a[1:], b)):
    print(i, x, y, x - y)
for i, (x, y) in enumerate(zip(a, b), 10):
    if i == 11:
        continue
    print(i, x + y)
