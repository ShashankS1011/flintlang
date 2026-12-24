# Same output under CPython and Flint: math functions, int / int rounding, and int-vs-float comparisons.
# flint: native
import math

print(math.log(8, 2), math.log(100, 10), math.log(2.5), math.log2(1024), math.log10(0.001), math.sqrt(-0.0))
print(math.exp(-1000), math.hypot(1.7e308, 1.7e308), math.atan2(0, -0.0), math.pow(2, 0.5), math.pow(-8, 3))
print(math.log(float("inf")), math.exp(float("-inf")), math.fabs(-3), math.sin(0.5), math.acos(1))
a = 2 ** 60 + 1
b = 2 ** 62 + 7
print(a / 3, b / (2 ** 61 + 3), -a / 7, a / -a, 0 / -5, 9223372036854775807 / (2 ** 62 + 1), 7 / 2, -7 / 2)
for i in range(30):
    n = 3 ** 39 + i * 1000003
    print(n / (i + 7), end=" ")
print()
x = 2 ** 53 + 1
f = 2.0 ** 53
print(x == f, x != f, x > f, x >= f, x < f, x <= f, f < x, f == x)
big = 9223372036854775807
print(big < 2.0 ** 63, big == 2.0 ** 63, big > -2.0 ** 63, 3 == 3.0, 3 < 3.5, -3 > -3.5, 2 <= 2.0)
nan = float("nan")
print(1 < nan, 1 > nan, 1 == nan, 1 != nan, 1 <= nan, 1 >= nan)
