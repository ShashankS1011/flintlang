import numpy as np

# Python library for the matrix work, native Flint for the loop.
a = np.arange(12).reshape(3, 4)
b = a @ a.T
print(b)
print("trace", int(np.trace(b)), "mean", float(b.mean()))

total = 0
for i in range(10000000):
    total += i * i % 7
print("native loop", total)

col = a[:, 1]
print("column", col, "sum", int(col.sum()))
mask = b > 100
print("over 100:", int(mask.sum()))
