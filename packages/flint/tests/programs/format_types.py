# flint: native
# Format types that work on ints and floats alike, and 'c'.
n = 5
x = 2.5
print(f"{n:E}|{n:.3G}|{n:.1%}|{n:c}|{65:>3c}|{x:E}|{x:G}|{n:f}|{n:+.2e}")
print("{:x}|{:o}|{:b}|{:X}|{:d}|{}".format(255, 8, 5, 255, 7, "s"), f"{'ab':s}|{'ab':>4s}")
