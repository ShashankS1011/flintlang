# Same output under CPython and Flint: the native build meets ints past 64 bits and reruns in CPython,
# reading the same stdin again. (Without the rerun it would print wrapped, negative numbers.)
# flint: native
import sys

data = sys.stdin.read().split()
x = int(data[0])
total = 0
for w in data:
    total += int(w)
print("read", len(data), "numbers, total", total)
for i in range(70):
    x = x * 2
print(x, -x, abs(-x))
big = 9223372036854775807
print(big + 1, -big - 2, sum([big, big]), sum(v for v in [big, 1]))
