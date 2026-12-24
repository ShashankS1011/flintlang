# Same output under CPython and Flint: round() works on the exact binary value, ties to even.
# flint: native
xs = [2.675, 0.0005, 0.125, 0.375, 2.5, 3.5, -2.5, -0.5, 0.5, 1.005, 1234.5678, -1234.5678, 1e-7, 123456789.987654321,
      1e15, 5e-324, 0.0, -0.0, 0.1, 15.5, 25.0, 35.0, 1250.0, 1350.0, 149.99999999]
for x in xs:
    print(round(x), end=" ")
    for n in range(-4, 8):
        print(round(x, n), end=" ")
    print()
seed = 12345
for i in range(2000):
    seed = (seed * 1103515245 + 12345) % 2147483648
    x = (seed - 1073741824) / 997.0
    print(round(x, i % 7 - 2), round(x))
for v in [0, 5, 15, 25, 35, 1250, 1350, -1250, -15, 123456789, -987654321]:
    print(round(v), round(v, -1), round(v, -2), round(v, 2))
def later(a):
    return round(a, -1)
print(later(1234), later(55), later(65))
