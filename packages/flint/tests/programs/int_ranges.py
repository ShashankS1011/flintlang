# Same output under CPython and Flint: loops over small and huge ranges, where Flint may skip overflow
# checks only when the range bounds make overflow impossible.
# flint: native
big = 2 ** 61
for i in range(big, big + 3):
    print(i + 5, 3 * i - 2 ** 62, -i + 7)
t = 0
for i in range(1, 2000):
    t += 2 * i + 1
    t -= i - 3
print(t)
n = 0
for i in range(-50, 50, 7):
    n += 1
    print(5 * i - 1, i * -3, end=" ")
print(n)
