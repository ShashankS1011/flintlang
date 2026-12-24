# Same output under CPython and Flint: //, %, **, shifts, int() and float() parsing, math's int functions.
# flint: native
import math

print(int(" 1_000 "), int("0x1f", 16), int("0b101", 0), int("-0o17", 0), int("Z", 36), int("00", 0), int("007"))
print(int("+42"), int("\t-9223372036854775808\n"), int("ff", 16), int("0XFF", 0), int("1_2_3", 8))
print(float("1_0.5e1_0"), float(" -inf "), float("nan"), float("+.5"), float("5."), float("1E3"), float("-0"))
print(pow(3, 200, 7), pow(-3, 3, 5), pow(3, 3, -5), pow(5, 0, 1), pow(2, 62))
print(divmod(7.5, 2), divmod(-7, 2), divmod(7, -2), -7.5 // 2, 7.5 % -2, -0.0 % 5, 6.0 // -3, 1e300 // 1e-300)
print(2 ** -2, (-8.0) ** 3, (-2) ** 3, 2.0 ** 0.5, 0.0 ** 0, float("inf") ** -1, (-1.0) ** float("inf"))
print(1 << 62, -1 >> 70, 5 >> 64, -5 >> 1, 3 << 0, -(1 << 62) << 1)
print(math.gcd(-4, 6), math.lcm(-4, 6), math.comb(60, 30), math.comb(5, 7), math.factorial(20), math.isqrt(2 ** 62))
print(math.isqrt(9223372036854775807), math.floor(-2.5), math.ceil(2.000001), math.floor(7), int(-2.9), int(1e18))
x = -9223372036854775807 - 1
print(x // 1, x % -1, x % 7, x // 7, -x // 3 if x < 0 and False else 0)
for i in range(-3, 4):
    for j in [-3, -2, -1, 1, 2, 3]:
        print(i // j, i % j, end=" ")
print()
