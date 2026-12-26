# flint: native
# A variable that holds an int at one point and a float at another prints, divides and compares
# exactly as in Python: `x = 0` then `x += 0.5` is 0 before and 2.0 after.
x = 0
print(x, repr(x), str(x), f"{x}", f"{x:5}|{x:<4}|{x:.2f}")
for i in range(4):
    x += 0.5
print(x, repr(x), f"{x}", x // 1, x % 3, x / 2, -x, abs(-x), int(x), round(x))
n = 7
print(n // 2, n % 3, n / 2, n ** 2)
n = n + 0.0
print(n // 2, n % 3, n / 2, n ** 2)
k = 10
k //= 3
print(k)
k /= 2
print(k)
k = 2
k **= -1
print(k)
z = 3
z -= 3.5
print(z, z < 0, z == -0.5, z > -1, z <= -0.5, z >= 0, z != 0)
w = 5
print(w == 5.0, w < 5.5, 2 ** 53 + 1 == float(2 ** 53), divmod(w, 2))
w = 5.5
print(divmod(w, 2), w // 2, -w // 2)
t = True
print(t, t + 1)
t = 2
print(t)
b = 1 if n > 100 else 2.5
c = 1 if n < 100 else 2.5
print(b, c, b + c, max(b, c), min(b, c))
o = 0 or 2.5
print(o, 0.0 or 3, 2 and 0.0)
