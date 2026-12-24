# Same output under CPython and Flint: print(file=f) writes to the file, keywords that map to positions.
# flint: native
xs = [3, 1, 2]
print(sum(xs, start=10), round(2.675, ndigits=2), int("ff", base=16), pow(3, 4, mod=5))
with open("out.txt", "w") as f:
    print("to file", 1, 2.5, sep="|", file=f)
    print("second", [1, 2], end="!\n", file=f)
with open("out.txt") as f:
    print(f.read(), end="")
